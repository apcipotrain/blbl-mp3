# 哔哩 MP3

Windows 桌面音频导出工具。粘贴可公开播放且有权下载的 B 站视频链接，或选择电脑中的音视频文件，即可保存为 MP3。

Windows x64 用户可从发布页下载 `BiliMP3-Windows.zip`，按下面的步骤开始。通过 GitHub **Code → Download ZIP** 取得的是项目源码，请按下文的“从源码运行或重新打包”启动。[下载最新便携包](https://github.com/apcipotrain/blbl-mp3/releases/latest)

## 快速开始

1. 完整解压 `BiliMP3-Windows.zip`，进入 `BiliMP3` 文件夹，双击 `BiliMP3.exe`。请把旁边的 `_internal` 目录和程序放在一起。便携版已包含 Python 运行环境和 FFmpeg。
2. 复制 B 站链接，点 **粘贴并加入**；本地音视频则点 **添加文件…**，可以多选，也可以分几次选。每个来源在任务列表里各占一行。在输入框里手动输入或按 Ctrl+V 时，点 **加入队列** 即可查看待导出的项目。
3. 点 **开始导出 MP3**，程序会把输入框里的剩余内容也加入本轮。默认采用 192 kbps，保存到当前用户目录下的 `Music\BiliMP3`。导出期间可以继续添加，新增任务自动排在队尾，沿用本轮设置。
4. 列表显示每项的等待、处理、完成、失败或取消状态。选中一行可查看完整来源和结果，双击已完成的行可在资源管理器中定位 MP3。下一轮导出时，之前的记录会保留到关闭窗口。

## 链接、本地文件和批量处理

- **视频链接**支持普通投稿的 BV、av 链接和跳转到这类投稿的 `b23.tv` 短链。可直接粘贴一行带链接的分享文案。多 P 视频默认导出第一 P，保留地址中的 `?p=2` 即可选择第二 P。要导出多个分 P，请每行粘贴一个对应链接。
- **本地媒体**支持 FFmpeg 可独立读取且含音轨的文件，例如 MP4、MKV、M4A、WAV 和普通缓存文件。若视频轨和音频轨分开，请选含音频的文件，例如可独立播放的 `audio.m4s`。缺少初始化数据的分片、加密缓存以及仅含画面的文件无法直接导出音频。
- **批量导出**时可以混合链接和本地文件。开始前可用 Ctrl 或 Shift 多选待导出的行并移除。任务依次运行，一项失败后会继续处理后面的任务。点击 **取消本轮** 可停止当前任务和所有尚未开始的任务，包括中途追加的项目。取消网络任务可能需要等待当前请求返回。
- **命名与音质**可选 128、192、256、320 kbps。文件名留空时采用视频标题或本地文件名。批量时填入 `课程`，会得到 `课程-01.mp3`、`课程-02.mp3` 等文件。已有同名文件时，新文件会自动加上 ` (2)` 等序号。提高输出码率无法恢复源音频已经损失的细节。
  如果最初只提交一项并指定名称 `课程`，首项保存为 `课程.mp3`，中途追加的任务从 `课程-02.mp3` 继续编号。

## 常见问题

| 遇到的情况 | 处理方法 |
| --- | --- |
| 链接导出失败 | 确认地址指向普通视频，并检查视频在退出登录后是否可播放。若短链跳转失败，可复制浏览器地址栏中的完整视频链接。导出依赖 B 站当前的网页和媒体接口。 |
| 提示文件中没有音轨 | 在同一缓存目录选择音频轨文件，或选择带声音的完整视频。 |
| 找不到 FFmpeg | 便携版请重新完整解压。源码运行时，请将带有 libmp3lame 编码器的 FFmpeg 加入 PATH。 |
| 写入失败 | 选择当前账户可写入的文件夹，并为下载、转码中的临时文件和最终 MP3 预留空间。 |

## 从源码运行或重新打包

开发环境使用 Windows x64、Python 3.11 和 Tkinter。在源码根目录打开 PowerShell，运行以下命令。首次安装依赖需要联网。

源码模式还需要可从 PATH 启动的 FFmpeg，并启用 `libmp3lame` 编码器。可运行 `ffmpeg -version` 检查是否已安装。[FFmpeg 官方下载入口](https://ffmpeg.org/download.html)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_app.py
```

运行自动化测试前，将 FFmpeg 加入 PATH。测试会生成短音视频样本，校验输出编码、码率、时长，以及批量处理和文件保护行为。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

在源码根目录运行构建脚本，可生成目录版 `dist\BiliMP3\BiliMP3.exe` 和便携包 `dist\BiliMP3-Windows.zip`。脚本自动安装构建依赖并内置 FFmpeg。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
```

在线解析使用 yt-dlp，音频转码使用 FFmpeg。[yt-dlp 项目](https://github.com/yt-dlp/yt-dlp) · [FFmpeg 文档](https://ffmpeg.org/ffmpeg.html)

## 贡献与许可

欢迎提交问题和拉取请求。修改前可查看开发步骤、测试命令和报告安全问题的渠道。[贡献指南](CONTRIBUTING.md) · [安全问题报告](SECURITY.md)

项目原创代码、图标和文档采用 MIT 许可证。便携包所含组件保留各自的许可与版权声明。[MIT 许可证](LICENSE) · [第三方组件与发行说明](THIRD_PARTY_NOTICES.md)
