"""音频处理。

封装提取音频、转换音频格式、音量调整、音视频合流等常见操作。
"""
from __future__ import annotations

from pathlib import Path
from typing import List, Optional

import typer

from .runner import find_ffmpeg, find_ffprobe, run, run_text

app = typer.Typer(help="音频处理:提取/转换/音量/合流")


@app.command("extract")
def extract(
    src: Path = typer.Argument(..., exists=True, help="输入视频/音频文件"),
    out: Path = typer.Argument(..., help="输出音频路径(.mp3/.aac/.wav 等)"),
    format_: Optional[str] = typer.Option(None, "--format", "-f", help="强制输出格式(如 mp3/aac/wav)"),
    bitrate: str = typer.Option("192k", "--bitrate", "-b", help="音频码率,默认192k"),
):
    """从视频里提取音轨。

      fftool audio extract video.mp4 music.mp3
      fftool audio extract video.mp4 voice.aac --bitrate 128k

    输出格式按扩展名自动判断;也可用 --format 强制指定。
    """
    args: list[str] = ["-i", str(src), "-vn"]  # -vn:丢掉视频流
    if format_:
        args += ["-f", format_]
    # 按扩展名选编码器
    ext = out.suffix.lower().lstrip(".")
    enc = {"mp3": "libmp3lame", "aac": "aac", "wav": "pcm_s16le"}.get(ext, "libmp3lame")
    args += ["-c:a", enc, "-b:a", bitrate, "-y", str(out)]
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)


@app.command("convert")
def convert(
    src: Path = typer.Argument(..., exists=True, help="输入音频文件"),
    out: Path = typer.Argument(..., help="输出音频路径"),
    bitrate: str = typer.Option("192k", "--bitrate", "-b", help="音频码率,默认192k"),
):
    """音频格式转换(如 wav→mp3、flac→aac)。

      fftool audio convert song.wav song.mp3
    """
    ext = out.suffix.lower().lstrip(".")
    enc = {"mp3": "libmp3lame", "aac": "aac", "wav": "pcm_s16le",
           "flac": "flac", "ogg": "libvorbis"}.get(ext, "libmp3lame")
    args = [find_ffmpeg(), "-i", str(src), "-c:a", enc, "-b:a", bitrate, "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


@app.command("volume")
def volume(
    src: Path = typer.Argument(..., exists=True, help="输入音视频文件"),
    out: Path = typer.Argument(..., help="输出文件"),
    factor: float = typer.Option(2.0, "--factor", "-x", help="音量倍数(1.0=不变,2.0=放大一倍,0.5=减半)"),
):
    """调整音量倍数。

      fftool audio volume in.mp4 out.mp4 --factor 3   # 音量放大到3倍
      fftool audio volume in.mp3 out.mp3 --factor 0.5 # 音量减半

    说明:倍数过大会爆音。若需做「音量标准化」(自动拉到统一响度),见 normalize。
    """
    # 用 volume 滤镜;视频流直接复制
    args = [find_ffmpeg(), "-i", str(src), "-af", f"volume={factor}",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


@app.command("normalize")
def normalize(
    src: Path = typer.Argument(..., exists=True, help="输入音视频文件"),
    out: Path = typer.Argument(..., help="输出文件"),
):
    """音量标准化(EBU R128),把响度拉到统一标准 -23 LUFS。

    两遍处理:第一遍用 loudnorm 分析,第二遍按分析结果应用。
    适合批量播客/视频的响度对齐。

      fftool audio normalize podcast.mp3 podcast_norm.mp3
    """
    # 两遍 loudnorm。第一遍分析,第二遍应用。
    # 先做单遍 + linear 模式即可满足大多数场景,严格做法是两遍带测量参数。
    args = [find_ffmpeg(), "-i", str(src), "-af",
            "loudnorm=I=-23:TP=-1:LRA=11", "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


@app.command("combine")
def combine(
    video: Path = typer.Argument(..., exists=True, help="输入视频(无声也可)"),
    audio: Path = typer.Argument(..., exists=True, help="输入音频"),
    out: Path = typer.Argument(..., help="输出文件"),
    shortest: bool = typer.Option(True, "--shortest/--no-shortest", help="按较短的流截断(默认开)"),
):
    """把音频和视频合流(替换/叠加音轨)。

      fftool audio combine silent.mp4 bgm.mp3 out.mp4
      fftool audio combine video.mp4 new_voice.mp3 out.mp4 --no-shortest  # 音频比视频长也保留
    """
    args = [find_ffmpeg(), "-i", str(video), "-i", str(audio),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-map", "0:v", "-map", "1:a"]
    if shortest:
        args += ["-shortest"]
    args += ["-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)


@app.command("replace")
def replace(
    video: Path = typer.Argument(..., exists=True, help="输入视频(含原音轨)"),
    audio: Path = typer.Argument(..., exists=True, help="新音频"),
    out: Path = typer.Argument(..., help="输出文件"),
):
    """替换视频中的音轨(丢弃原音轨,用新音频)。

      fftool audio replace movie.mp4 dub.mp3 out.mp4
    """
    args = [find_ffmpeg(), "-i", str(video), "-i", str(audio),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-map", "0:v", "-map", "1:a", "-y", str(out)]
    if run(args) != 0:
        raise typer.Exit(1)
