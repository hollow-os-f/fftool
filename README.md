# fftool

对 ffmpeg 的中文命令行二次封装。把转码/压缩、裁剪/合并、音频、GIF/截图等高频操作
封装成易读的子命令,省去手写一堆 `-c:v` / `-b:v` / `-vf` 参数。

## 安装

前置:系统已装 ffmpeg(在 PATH 里能用 `ffmpeg -version`)。

```bash
cd C:\Users\ewsz\fftool
pip install -e .
```

安装后即可全局使用 `fftool` 命令。也可用环境变量指定 ffmpeg 位置:

```bash
set FFTOOL_FFMPEG=D:\ffmpeg\bin\ffmpeg.exe
set FFTOOL_FFPROBE=D:\ffmpeg\bin\ffprobe.exe
```

## 命令总览

```
fftool conv    转码与压缩    to-mp4 / to-h265 / to-gif / compress
fftool cut     裁剪与合并    cut / merge / split / trim
fftool audio   音频处理       extract / convert / volume / normalize / combine / replace
fftool frame   GIF 与截图     screenshot / frames / thumbnails
fftool info    查看媒体信息(= ffprobe)
fftool pass    透传原始 ffmpeg 参数
```

每个子命令都有中文帮助,例如 `fftool conv to-mp4 --help`。

## 示例

### 转码 / 压缩
```bash
fftool conv to-mp4 in.mov out.mp4 --crf 20 --scale 1280:-1   # 转 H.264/AAC mp4
fftool conv to-h265 in.mov out.mkv                            # 转 H.265,体积减半
fftool conv compress big.mov out.mp4 --target-mb 8 --scale 720:-1  # 压到8MB
fftool conv to-gif in.mp4 out.gif --width 320 --fps 12 --start 5 --duration 3
```

### 裁剪 / 合并
```bash
fftool cut cut in.mp4 clip.mp4 --start 00:01:00 --duration 30      # 截取片段(流复制)
fftool cut cut in.mp4 clip.mp4 --start 5 --end 20 --re-encode      # 精确裁剪
fftool cut merge p1.mp4 p2.mp4 p3.mp4 out.mp4                     # 拼接(需同规格)
fftool cut merge p1.mp4 p2.mp4 out.mp4 --re-encode                # 不同规格用重编码
fftool cut split long.mp4 ./segs --segment 120                    # 每120秒切一段
fftool cut trim in.mp4 out.mp4 --head 5 --tail 8                  # 去掉片头片尾
```

### 音频
```bash
fftool audio extract video.mp4 music.mp3 --bitrate 192k   # 提取音轨
fftool audio convert song.wav song.mp3                    # 音频转码
fftool audio volume in.mp4 out.mp4 --factor 3            # 音量放大3倍
fftool audio normalize podcast.mp3 out.mp3               # 响度标准化
fftool audio combine silent.mp4 bgm.mp3 out.mp4          # 音视频合流
fftool audio replace movie.mp4 dub.mp3 out.mp4           # 替换音轨
```

### GIF / 截图
```bash
fftool frame screenshot video.mp4 shot.png --time 00:01:30 --width 1280  # 单帧截图
fftool frame frames video.mp4 ./shots --fps 0.5                          # 每2秒一张
fftool frame thumbnails video.mp4 thumb.png --tiles 4x4 --width 240       # 网格缩略图
```

### 其他
```bash
fftool info video.mp4           # 查看媒体信息
fftool info video.mp4 --json    # JSON 输出
fftool pass -- -i in.mp4 -vf reverse out.mp4   # 透传原始 ffmpeg 参数
```

## 设计说明

- 直接用 `subprocess` 调系统里的 ffmpeg,不绑定特定 ffmpeg 版本,ffmpeg 升级后本工具无需改动。
- 命令以参数列表形式构建,不拼接字符串,避免空格/特殊字符导致的解析错误。
- 执行前打印实际命令,便于对照学习 ffmpeg 本身。
- 流复制(copy)优先:能不重编码就不重编码,快且无质量损失;需要精确/转码时再开 `--re-encode`。
