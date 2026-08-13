"""转码 / 压缩。

把「格式转换」「指定编码/分辨率/码率」「体积压缩」等高频需求封装成易读的子命令,
省去手写一堆 -c:v / -b:v / -vf 参数。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

import typer

from .runner import find_ffmpeg, find_ffprobe, run, run_text

app = typer.Typer(help="转码与压缩:格式转换、指定编码/分辨率/码率、体积压缩")


def _probe_duration(path: Path) -> Optional[float]:
    """用 ffprobe 读时长(秒)。失败返回 None。"""
    cmd = [find_ffprobe(), "-v", "error", "-show_format",
           "-print_format", "json", str(path)]
    out = run_text(cmd)
    if not out:
        return None
    try:
        return float(json.loads(out)["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        return None


@app.command("to-mp4")
def to_mp4(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出 .mp4 路径"),
    crf: int = typer.Option(23, "--crf", "-q", help="质量(0-51,越小越清晰越大;默认23,18≈视觉无损)"),
    scale: Optional[str] = typer.Option(None, "--scale", "-s", help="缩放,如 1280:-1(宽1280,高度自适应)"),
    preset: str = typer.Option("medium", "--preset", "-p", help="x264编码速度档:ultrafast~veryslow,越慢体积越小"),
    copy_audio: bool = typer.Option(False, "--copy-audio", help="音频直接复制不重编码(默认重编码为AAC)"),
):
    """转换为 H.264/AAC 的 mp4,兼容性最好(网页/手机/办公软件)。

    常见组合:
      fftool conv to-mp4 in.mov out.mp4 --crf 20 --scale 1280:-1
      # 相当于 ffmpeg -i in.mov -c:v libx264 -crf 20 -preset medium -vf scale=1280:-1 ...
    """
    args: list[str] = ["-i", str(src)]
    if scale:
        args += ["-vf", f"scale={scale}"]
    args += ["-c:v", "libx264", "-crf", str(crf), "-preset", preset]
    args += ["-c:a", "copy" if copy_audio else "aac", "-b:a", "192k"]
    args += ["-movflags", "+faststart", "-y", str(out)]  # faststart:网页可边下边播
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)


@app.command("to-h265")
def to_h265(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出路径(推荐 .mp4/.mkv)"),
    crf: int = typer.Option(28, "--crf", "-q", help="质量(0-51,默认28,H.265同质量码率约为H.264一半)"),
    scale: Optional[str] = typer.Option(None, "--scale", "-s", help="缩放,如 1280:-1"),
    preset: str = typer.Option("medium", "--preset", "-p", help="x265编码速度档"),
):
    """转 H.265/HEVC,同等画质下体积约为 H.264 的一半,适合存档与带宽受限场景。

    适合在支持 H.265 的设备/播放器上使用;目标设备较旧时用 to-mp4 更稳妥。
    """
    args: list[str] = ["-i", str(src)]
    if scale:
        args += ["-vf", f"scale={scale}"]
    args += ["-c:v", "libx265", "-crf", str(crf), "-preset", preset]
    args += ["-c:a", "aac", "-b:a", "192k", "-y", str(out)]
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)


@app.command("to-gif")
def to_gif(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出 .gif 路径"),
    width: int = typer.Option(480, "--width", "-w", help="GIF 宽度像素(高度按比例),默认480"),
    fps: int = typer.Option(15, "--fps", "-f", help="帧率,默认15(GIF帧率高体积涨很快)"),
    start: Optional[str] = typer.Option(None, "--start", "-ss", help="起始时间,如 00:00:10 或 10(秒)"),
    duration: Optional[float] = typer.Option(None, "--duration", "-t", help="时长(秒)"),
):
    """视频转 GIF。用调色板两遍法优化画质,体积远小于直接转。

      fftool conv to-gif in.mp4 out.gif --width 320 --fps 12 --start 5 --duration 3
    """
    palette = out.with_suffix(".palette.png")
    base: list[str] = []
    if start:
        base += ["-ss", str(start)]
    base += ["-i", str(src)]
    if duration:
        base += ["-t", str(duration)]

    # pass 1: 生成调色板
    p1 = [find_ffmpeg(), *base, "-vf",
          f"fps={fps},scale={width}:-1:flags=lanczos,palettegen", "-y", str(palette)]
    # pass 2: 用调色板生成 GIF
    p2 = [find_ffmpeg(), *base, "-i", str(palette), "-filter_complex",
          f"[0:v]fps={fps},scale={width}:-1:flags=lanczos[v];[v][1:v]paletteuse", "-y", str(out)]

    if run(p1) != 0 or run(p2) != 0:
        raise typer.Exit(1)
    palette.unlink(missing_ok=True)  # 删除临时调色板


@app.command("compress")
def compress(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出路径"),
    target_mb: float = typer.Option(10.0, "--target-mb", "-m", help="目标体积(MB),工具按此反推两遍码率"),
    scale: Optional[str] = typer.Option(None, "--scale", "-s", help="缩放,如 720:-1"),
):
    """按目标体积压缩:先探测时长,反推目标码率,两遍编码逼近目标体积。

      fftool conv compress big.mov out.mp4 --target-mb 8 --scale 720:-1

    说明:两遍编码(2-pass)先分析再编码,在给定体积下画质更优;
    体积是估算值,不会精确等于目标,差异通常在 ±5% 内。
    """
    duration = _probe_duration(src)
    if not duration:
        typer.secho("无法读取视频时长,改用固定质量方式压缩。", fg=typer.colors.YELLOW)
        args = [find_ffmpeg(), "-i", str(src)]
        if scale:
            args += ["-vf", f"scale={scale}"]
        args += ["-c:v", "libx264", "-crf", "28", "-preset", "veryfast",
                 "-c:a", "aac", "-b:a", "128k", "-y", str(out)]
        if run(args) != 0:
            raise typer.Exit(1)
        return

    # 目标码率(kbps)= 目标体积(MB)*1024*8 / 时长(s) - 音频码率
    audio_kbps = 128
    target_kbps = max(100, int(target_mb * 1024 * 8 / duration) - audio_kbps)
    typer.echo(f"时长 {duration:.1f}s,目标视频码率 ≈ {target_kbps} kbps")

    log = str(out.with_suffix(".log"))
    vf = f"scale={scale}," if scale else None
    # pass 1: 分析
    p1 = [find_ffmpeg(), "-y", "-i", str(src), "-c:v", "libx264", "-b:v",
          f"{target_kbps}k", "-pass", "1", "-passlogfile", log, "-an"]
    if vf:
        p1 += ["-vf", vf.rstrip(",")]
    p1 += ["-f", "null", os.devnull]
    # pass 2: 编码
    p2 = [find_ffmpeg(), "-y", "-i", str(src), "-c:v", "libx264", "-b:v",
          f"{target_kbps}k", "-pass", "2", "-passlogfile", log, "-c:a", "aac",
          "-b:a", f"{audio_kbps}k", "-movflags", "+faststart", "-y", str(out)]
    if vf:
        p2 += ["-vf", vf.rstrip(",")]

    if run(p1) != 0 or run(p2) != 0:
        raise typer.Exit(1)
    Path(log).unlink(missing_ok=True)
