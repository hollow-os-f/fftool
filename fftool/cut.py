"""裁剪 / 合并。

封装时间轴裁剪、多段拼接、去掉首尾等需求。
裁剪分两种:流复制(秒级完成,无质量损失)与重编码(支持精确到帧的精确裁剪)。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

from .runner import find_ffmpeg, find_ffprobe, run, run_text

app = typer.Typer(help="裁剪与合并:按时间截取、多段拼接、合并多文件")


@app.command("cut")
def cut(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出文件"),
    start: Optional[str] = typer.Option(None, "--start", "-ss", help="起始时间,如 00:01:30 或 90(秒)"),
    end: Optional[str] = typer.Option(None, "--end", "-to", help="结束时间,如 00:02:00 或 120(秒)"),
    duration: Optional[float] = typer.Option(None, "--duration", "-t", help="时长(秒);与 --end 二选一"),
    re_encode: bool = typer.Option(False, "--re-encode", help="重编码(默认流复制,最快;需精确截帧或转码时开启)"),
):
    """按时间截取片段。

    默认流复制(-c copy):按关键帧对齐,秒级完成,无质量损失,但起止点可能略有偏移;
    --re-encode:重编码,可精确到指定时间,但较慢且有重编码损失。

      fftool cut cut in.mp4 clip.mp4 --start 00:01:00 --duration 30
      fftool cut cut in.mp4 clip.mp4 --start 5 --end 20 --re-encode   # 精确裁剪
    """
    if duration is not None and end is not None:
        typer.secho("--duration 与 --end 不能同时指定。", fg=typer.colors.RED)
        raise typer.Exit(1)

    # -ss 放在 -i 后面更精确(会先解码到该点);流复制模式下按关键帧对齐。
    args: list[str] = ["-i", str(src)]
    if start:
        args += ["-ss", str(start)]
    if end:
        args += ["-to", str(end)]
    if duration:
        args += ["-t", str(duration)]
    if re_encode:
        args += ["-c:v", "libx264", "-crf", "23", "-c:a", "aac"]
    else:
        args += ["-c", "copy"]
    args += ["-y", str(out)]
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)


@app.command("merge")
def merge(
    inputs: List[Path] = typer.Argument(..., help="要合并的文件(至少2个)"),
    out: Path = typer.Argument(..., help="输出文件"),
    re_encode: bool = typer.Option(False, "--re-encode", help="重编码合并(默认 concat 流复制,最快)"),
):
    """合并多个视频/音频文件。

    默认用 concat demuxer + 流复制:要求各文件编码/分辨率/采样率一致,速度极快;
    若文件规格不一,加 --re-encode 重编码合并(慢但通用)。

      fftool cut merge p1.mp4 p2.mp4 p3.mp4 out.mp4
    """
    if len(inputs) < 2:
        typer.secho("至少需要两个输入文件。", fg=typer.colors.RED)
        raise typer.Exit(1)

    if not re_encode:
        # concat demuxer:写一个列表文件 -i list.txt -c copy
        list_file = out.with_suffix(".concat.txt")
        list_file.write_text(
            "".join(f"file '{p.as_posix()}'\n" for p in inputs),
            encoding="utf-8",
        )
        args = [find_ffmpeg(), "-f", "concat", "-safe", "0",
                "-i", str(list_file), "-c", "copy", "-y", str(out)]
        code = run(args)
        list_file.unlink(missing_ok=True)
        if code != 0:
            typer.secho("流复制合并失败,可能是文件规格不一致,试试加 --re-encode。",
                        fg=typer.colors.YELLOW)
            raise typer.Exit(1)
    else:
        # 重编码:多个 -i + filter_complex concat
        fcs = "".join(f"[{i}:v][{i}:a]" for i in range(len(inputs)))
        args = [find_ffmpeg()]
        for p in inputs:
            args += ["-i", str(p)]
        args += ["-filter_complex", f"{fcs}concat=n={len(inputs)}:v=1:a=1[v][a]",
                 "-map", "[v]", "-map", "[a]",
                 "-c:v", "libx264", "-crf", "23", "-c:a", "aac", "-y", str(out)]
        if run(args) != 0:
            raise typer.Exit(1)


@app.command("split")
def split(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out_dir: Path = typer.Argument(..., help="输出目录"),
    segment: float = typer.Option(60.0, "--segment", "-s", help="每段时长(秒),默认60"),
):
    """按固定时长切分成多段(流复制,快)。输出 out_001.mp4 / out_002.mp4 ...

      fftool cut split long.mp4 ./segs --segment 120
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(out_dir / "out_%03d") + Path(src).suffix
    args = [find_ffmpeg(), "-i", str(src), "-c", "copy",
            "-map", "0", "-f", "segment", "-segment_time", str(segment),
            "-reset_timestamps", "1", "-y", pattern]
    if run(args) != 0:
        raise typer.Exit(1)


@app.command("trim")
def trim(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出文件"),
    head: Optional[float] = typer.Option(None, "--head", help="去掉开头多少秒"),
    tail: Optional[float] = typer.Option(None, "--tail", help="去掉结尾多少秒"),
):
    """去掉片头片尾(等价于计算起止时间后裁剪)。流复制。

      fftool cut trim in.mp4 out.mp4 --head 5 --tail 8   # 去掉开头5秒和结尾8秒
    """
    duration = _probe_duration(src)
    if not duration:
        typer.secho("无法读取时长。", fg=typer.colors.RED)
        raise typer.Exit(1)
    start = head or 0
    end = duration - (tail or 0)
    if start >= end:
        typer.secho("裁剪后时长为0或负,检查 --head/--tail。", fg=typer.colors.RED)
        raise typer.Exit(1)
    args = [find_ffmpeg(), "-i", str(src), "-ss", str(start), "-to", str(end),
            "-c", "copy", "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


def _probe_duration(path: Path) -> Optional[float]:
    """用 ffprobe 读时长(秒)。"""
    cmd = [find_ffprobe(), "-v", "error", "-show_format",
           "-print_format", "json", str(path)]
    out = run_text(cmd)
    if not out:
        return None
    try:
        return float(json.loads(out)["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        return None
