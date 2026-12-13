# 参与哔哩 MP3

欢迎贡献问题报告、文档和代码。程序面向 Windows x64 用户，在线输入支持哔哩哔哩普通公开视频，本地输入支持 FFmpeg 可独立读取且含音轨的文件。

## 报告问题

请说明 Windows 版本、源码或便携包版本、输入类型、复现步骤、预期结果，以及“导出记录”中的错误。可以用合成音视频或允许公开分享的链接举例。请先移除日志里的账号、Cookie、令牌和个人目录信息。涉及安全问题时，请参阅仓库中的 [安全报告说明](SECURITY.md)。

## 本地开发

1. Fork 仓库并克隆到本地，从 `main` 创建工作分支。
2. 按 [README](README.md) 安装 Python 3.11、项目依赖和带 `libmp3lame` 的 FFmpeg。
3. 运行下列命令。测试会动态生成媒体样本，并以模拟响应验证在线下载流程，可以离线运行。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

界面位于 `blbl_mp3/gui.py`，链接解析、转码与输出命名位于 `blbl_mp3/core.py`。修改界面时，用 `run_app.py` 核对涉及的操作；修改打包方式时，用 `build.ps1` 检查解压后的程序及随包许可文件。

## 提交拉取请求

在拉取请求中说明改动解决的问题、使用者能观察到的变化和验证结果。修复可复现的错误时，请尽量附上覆盖该情形的测试。引入第三方代码或更换随包二进制时，注明来源、版本、许可，并同步更新 [第三方说明](THIRD_PARTY_NOTICES.md)。

## 发布 Windows 版本

维护者在 `main` 更新 `VERSION`（例如 `0.1.0`）会启动发布构建。GitHub Actions 从固定源码构建 FFmpeg，在 Windows 上打包、运行测试，成功后为该提交创建同名版本标签（如 `v0.1.0`）和 Release。下载页提供便携包、FFmpeg 对应源码和 SHA-256 校验文件。尚未发布的版本也可从 Actions 手动重跑 **Publish Windows package**。
