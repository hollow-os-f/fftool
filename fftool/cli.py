"""fftool 命令行入口。

四类子命令:
  conv   转码/压缩    to-mp4 / to-h265 / to-gif / compress
  cut    裁剪/合并   cut / merge / split / trim
  audio  音频处理     extract / convert / volume / normalize / combine / replace
  frame  GIF/截图     screenshot / frames / thumbnails

另有顶层命令 info(查看媒体信息)与 pass(透传原始 ffmpeg 参数)。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional

import typer

from . import __version__
from . import audio, conv, cut, frame
from .runner import find_ffmpeg, find_ffprobe, run, run_text

app = typer.Typer(
    name="fftool",
    help="ffmpeg 二次封装:转码/压缩、裁剪/合并、音频、GIF/截图。中文帮助。",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

# 注册四类子命令组
app.add_typer(conv.app, name="conv", help="转码与压缩")
app.add_typer(cut.app, name="cut", help="裁剪与合并")
app.add_typer(audio.app, name="audio", help="音频处理")
app.add_typer(frame.app, name="frame", help="GIF 与截图")


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: bool = typer.Option(False, "--version", "-V", help="显示版本号"),
):
    """fftool:对 ffmpeg 的中文命令行封装。"""
    if version:
        typer.echo(f"fftool {__version__}")
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


@app.command("info")
def info(
    src: Path = typer.Argument(..., exists=True, help="媒体文件"),
    json_out: bool = typer.Option(False, "--json", help="以 JSON 输出(便于程序解析)"),
):
    """查看媒体信息(编码、时长、码率、流信息)。等价 ffprobe。

      fftool info video.mp4
      fftool info video.mp4 --json
    """
    if json_out:
        cmd = [find_ffprobe(), "-v", "quiet", "-show_format",
               "-show_streams", "-print_format", "json", str(src)]
        out = run_text(cmd)
        typer.echo(out or "")
        return
    # 人类可读:直接用 ffprobe 默认输出
    cmd = [find_ffprobe(), str(src)]
    if run(cmd) != 0:
        raise typer.Exit(1)


@app.command("pass")
def pass_through(
    args: List[str] = typer.Argument(None, help="透传给 ffmpeg 的原始参数(建议用 -- 分隔)"),
):
    """透传原始 ffmpeg 参数(本工具未覆盖的场景可直接用)。

      fftool pass -- -i in.mp4 -vf reverse out.mp4
    """
    if not args:
        typer.secho("用法:fftool pass -- <ffmpeg 原始参数>", fg=typer.colors.YELLOW)
        raise typer.Exit(1)
    if run([find_ffmpeg(), *args]) != 0:
        raise typer.Exit(1)
