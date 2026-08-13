"""命令执行核心:定位 ffmpeg / ffprobe,统一构建与调用子进程。

设计要点
--------
* 不引入第三方依赖调用 ffmpeg——直接用 subprocess 调系统里的 ffmpeg 可执行文件,
  这样 ffmpeg 升级后本工具无需改动。
* 所有命令以「参数列表」形式构建(不用字符串拼接),避免空格/特殊字符导致的注入与解析错误。
* 默认打印将要执行的命令;失败时把 ffmpeg 原始错误回显给用户,便于排错。
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Optional

# ffmpeg / ffprobe 可执行文件名。Windows 上 subprocess 会自动补 .exe。
_FFMPEG = os.environ.get("FFTOOL_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
_FFPROBE = os.environ.get("FFTOOL_FFPROBE") or shutil.which("ffprobe") or "ffprobe"


def find_ffmpeg() -> str:
    """返回 ffmpeg 可执行文件路径。

    优先级:环境变量 FFTOOL_FFMPEG > PATH 里的 ffmpeg > 字面量 "ffmpeg"。
    设环境变量可以指向非默认安装或绿色版 ffmpeg。
    """
    return _FFMPEG


def find_ffprobe() -> str:
    """返回 ffprobe 可执行文件路径。同上优先级。"""
    return _FFPROBE


def build_cmd(binary: str, args: list[str]) -> list[str]:
    """把可执行文件与参数拼成最终命令列表(便于打印与执行)。"""
    return [binary, *args]


def run(cmd: list[str], quiet: bool = False) -> int:
    """执行命令,实时透传输出。

    quiet=True 时抑制正常输出(适合需要解析 stdout 的内部调用)。
    返回码非 0 时抛错并回显 ffmpeg 的 stderr,帮助定位问题。
    """
    if not quiet:
        # 让用户看到实际执行的完整命令,方便对照与学习 ffmpeg 本身
        print("→", " ".join(f'"{c}"' if " " in c else c for c in cmd))
    result = subprocess.run(cmd, capture_output=quiet)
    if quiet:
        # 把静默模式下捕获的输出透传出来
        if result.stdout:
            print(result.stdout.decode("utf-8", "replace"), end="")
    if result.returncode != 0 and quiet:
        # 静默模式失败时,一定要把 ffmpeg 的报错亮出来
        if result.stderr:
            print(result.stderr.decode("utf-8", "replace"), file=os.sys.stderr)
    return result.returncode


def run_text(cmd: list[str]) -> Optional[str]:
    """执行命令并返回 stdout 文本(供解析 json/元数据用)。失败返回 None。"""
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if result.returncode != 0:
        if result.stderr:
            print(result.stderr, end="", file=os.sys.stderr)
        return None
    return result.stdout
