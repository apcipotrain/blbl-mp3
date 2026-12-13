# 第三方组件与发行说明

本项目的原创代码、图标和文档适用根目录的 [项目许可证](LICENSE)。下表列出应用直接使用或由构建脚本引入的主要组件。处理视频或音频的权利取决于素材本身的授权。

| 组件 | 用途 | 许可与来源 |
| --- | --- | --- |
| yt-dlp | 通过 Python API 解析 B 站链接、下载媒体 | Python wheel 声明为 Unlicense。随包附上 `licenses/yt-dlp.txt`。[上游许可说明](https://github.com/yt-dlp/yt-dlp#licensing) |
| FFmpeg | 程序以独立子进程调用 `ffmpeg.exe` 编码 MP3 | 默认 Windows 构建启用了 GPL 组件和 version3，`ffmpeg -L` 声明为 GPL-3.0-or-later。[许可全文](licenses/FFmpeg-GPL-3.0.txt) · [FFmpeg 许可说明](https://ffmpeg.org/legal.html) |
| imageio-ffmpeg | 构建时从 Windows wheel 中取得 FFmpeg 可执行文件 | Python 包使用 BSD-2-Clause，所携带的 FFmpeg 有自己的许可。[上游项目](https://github.com/imageio/imageio-ffmpeg) |
| CPython、Tcl/Tk | 运行时和桌面界面 | Python 发行版使用 PSF 许可并随附所含组件的声明；Tcl/Tk 保留各自版权和许可。便携包中见 `licenses/Python.txt` 和 `licenses/Tk.txt`。[Python](https://docs.python.org/3/license.html) · [Tcl/Tk](https://www.tcl-lang.org/software/tcltk/license.html) |
| PyInstaller | 在 Windows 上构建启动程序及依赖目录 | GPL-2.0-or-later，含 bootloader exception。便携包中见 `licenses/PyInstaller.txt`。[上游许可](https://pyinstaller.org/en/stable/license.html) |

## 核对 FFmpeg 构建

GitHub Release 的 Windows 便携包使用从源码编译的 FFmpeg 9.0.2（提交 `946fcce07b6dcd0331c8cc609192aeff5e1924f8`）、LAME 3.100 和 zlib 1.3.1。FFmpeg 以独立进程在本机处理音频，构建启用了 GPL 和 version3。随包的 `licenses/` 目录保留了 FFmpeg、LAME 和 zlib 的许可。每个下载页附有 `FFmpeg-corresponding-source.zip`，内含这三个组件的完整源文件、校验值和实际使用的构建脚本。在安装了脚本所列编译工具的 Ubuntu 24.04 上，解压此源码包后运行 `bash build-release-ffmpeg.sh encoder` 即可离线重建编码器。[公开发布页](https://github.com/apcipotrain/blbl-mp3/releases)

当前默认使用 `imageio-ffmpeg==0.8.2` 的 Windows x64 wheel，其中的可执行文件自报版本为 `9.0.2-essentials_build-www.gyan.dev`。该文件的 SHA-256 为 `3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec`。打包脚本将实际使用文件的 SHA-256、版本、配置和许可输出写入 `licenses/FFmpeg.txt`。使用自定义构建时，请以该次记录为准。[FFmpeg 9.0.2 源码](https://github.com/FFmpeg/FFmpeg/tree/n9.0.2) · [Gyan 构建与库列表](https://www.gyan.dev/ffmpeg/builds/)

## 发布源码与便携包

Git 源码仓库提供应用代码、测试和构建脚本。`build/`、`dist/`、本机虚拟环境和导出的音频已列入 Git 忽略规则。使用者可以自行安装 FFmpeg，也可以按 README 在本机生成便携包。

若在下载页分发内含 GPL 版 FFmpeg 的 ZIP，请随二进制保留许可和版权声明，并在同一下载位置提供与实际二进制匹配的完整对应源码，或给出可免费取得该源码的明确地址。对应源码应覆盖适用的编入库、补丁及构建脚本。上面的 FFmpeg 源码标签仅标识 FFmpeg 主项目；发布者还需核实该构建所用的库和构建材料。该要求见 [GPLv3 第 1 条与第 6(d) 条](licenses/FFmpeg-GPL-3.0.txt)。
