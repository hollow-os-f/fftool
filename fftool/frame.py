"""GIF / 截图。

封装视频转 GIF、按时间或间隔截取帧、生成网格缩略图等。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import typer

from .runner import find_ffmpeg, run

app = typer.Typer(help="GIF 与截图:视频转GIF、按时间或间隔截帧、缩略图")


@app.command("screenshot")
def screenshot(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出图片(.png/.jpg)"),
    time: str = typer.Option("00:00:01", "--time", "-t", help="截图时间点,如 00:00:30 或 30(秒)"),
    width: Optional[int] = typer.Option(None, "--width", "-w", help="缩放宽度(高度按比例)"),
):
    """在指定时间点截一帧作为图片。

      fftool frame screenshot video.mp4 shot.png --time 00:01:30 --width 1280
    """
    args = ["-ss", str(time), "-i", str(src), "-frames:v", "1"]
    if width:
        args += ["-vf", f"scale={width}:-1"]
    args += ["-y", str(out)]
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)


@app.command("frames")
def frames(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out_dir: Path = typer.Argument(..., help="输出目录"),
    fps: float = typer.Option(1.0, "--fps", "-f", help="每秒截取多少帧,默认1(即每秒一张)"),
    start: Optional[str] = typer.Option(None, "--start", "-ss", help="起始时间,如 00:00:10 或 10(秒)"),
    duration: Optional[float] = typer.Option(None, "--duration", "-t", help="截取时长(秒)"),
    prefix: str = typer.Option("frame", "--prefix", "-p", help="输出文件名前缀"),
):
    """按帧率批量截图(每秒N张或每隔N秒一张)。

      fftool frame frames video.mp4 ./shots --fps 0.5   # 每2秒一张
      fftool frame frames video.mp4 ./shots --fps 2 --start 10 --duration 20

    输出 frame_%04d.png。
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(out_dir / f"{prefix}_%04d.png")
    args: list[str] = []
    if start:
        args += ["-ss", str(start)]
    args += ["-i", str(src)]
    if duration:
        args += ["-t", str(duration)]
    args += ["-vf", f"fps={fps}", "-y", pattern]
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)



@app.command("thumbnails")
def thumbnails(
    src: Path = typer.Argument(..., exists=True, help="输入视频文件"),
    out: Path = typer.Argument(..., help="输出图片(.png/.jpg)"),
    tiles: str = typer.Option("4x4", "--tiles", help="网格布局,如 4x4(16张)、3x3(9张)"),
    width: int = typer.Option(320, "--width", "-w", help="每格宽度像素,默认320"),
):
    """生成网格缩略图(把视频中均匀采样的若干帧拼成一张图)。

      fftool frame thumbnails video.mp4 thumb.png --tiles 4x4 --width 240

    常用于视频预览图(vtt/视频海报)。tile 数量即采样帧数。
    """
    # 用 fps 滤镜按视频时长采样出 NxM 帧,再用 tile 滤镜拼图
    nx, ny = _parse_tiles(tiles)
    count = nx * ny
    # 采样间隔(秒/帧)= 时长 / 帧数;fps=1/间隔 即每隔该秒数取一帧
    interval = _estimate_interval(src, count)
    args = [find_ffmpeg(), "-i", str(src), "-frames:v", "1",
            "-vf", (f"fps=1/{interval},"
                    f"scale={width}:-1,tile={nx}x{ny}"),
            "-an", "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


def _parse_tiles(tiles: str) -> tuple[int, int]:
    """解析 '4x4' / '3x3' 为 (cols, rows)。"""
    m = re.match(r"(\d+)[xX](\d+)", tiles)
    if not m:
        raise typer.BadParameter(f"无法解析 --tiles:{tiles},应为如 4x4")
    return int(m.group(1)), int(m.group(2))


def _estimate_interval(src: Path, count: int) -> float:
    """估算采样间隔(秒/帧),用 ffprobe 取时长。取不到时回退1。"""
    import json
    from .runner import find_ffprobe, run_text
    cmd = [find_ffprobe(), "-v", "error", "-show_format",
           "-print_format", "json", str(src)]
    out = run_text(cmd)
    if not out:
        return 1
    try:
        dur = float(json.loads(out)["format"]["duration"])
        return max(1, dur / count)
    except (KeyError, ValueError, TypeError):
        return 1
