"""Export a public Bilibili video or a local media file to MP3."""

from __future__ import annotations

import itertools
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Callable
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ExportError(Exception):
    """An export failure suitable for displaying to the user."""


class ExportCancelled(ExportError):
    """The user cancelled this task."""


Progress = Callable[[str], None]
Cancelled = Callable[[], bool]
BITRATES = (128, 192, 256, 320)
VIDEO_HOSTS = {"www.bilibili.com", "bilibili.com", "m.bilibili.com"}


def _check_cancelled(cancelled: Cancelled) -> None:
    if cancelled():
        raise ExportCancelled("任务已取消")


def _ffmpeg() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        executable = Path(bundle) / "ffmpeg.exe"
        if executable.is_file():
            return executable
    executable = shutil.which("ffmpeg")
    if executable:
        return Path(executable).resolve()
    raise ExportError("找不到 FFmpeg。请使用包含 FFmpeg 的打包版，或将 ffmpeg 加入 PATH。")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _short_link_target(url: str) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        # Inspect the destination before allowing the downloader to use it.
        with build_opener(_NoRedirect()).open(request, timeout=10):
            pass
    except HTTPError as exc:
        with exc:
            location = exc.headers.get("Location")
            if exc.code in {301, 302, 303, 307, 308} and location:
                return urljoin(url, location)
            raise ExportError(f"B 站短链接访问失败（HTTP {exc.code}）。") from exc
    except (URLError, OSError) as exc:
        raise ExportError(f"无法连接 b23.tv，请检查网络。{exc}") from exc
    raise ExportError("短链接未跳转到视频，请复制浏览器地址栏中的 B 站视频链接。")


def _video_url(source: str, *, allow_short: bool = True) -> str:
    parts = urlsplit(source)
    if parts.scheme.lower() not in {"http", "https"} or parts.username is not None:
        raise ExportError("请输入 B 站视频的 HTTP 或 HTTPS 链接。")
    # Checking netloc also rejects credentials and unexpected ports.
    host = parts.netloc.lower()
    page = parse_qs(parts.query, keep_blank_values=True).get("p", [None])[-1]
    if page is not None and not re.fullmatch(r"[1-9][0-9]{0,8}", page):
        raise ExportError("分 P 参数 p 应为正整数。")
    if host == "b23.tv" and allow_short:
        if not re.fullmatch(r"/[A-Za-z0-9_-]+/?", parts.path):
            raise ExportError("短链接格式无效，请粘贴完整的 b23.tv 视频链接。")
        target = _short_link_target(f"https://b23.tv{parts.path}")
        canonical = _video_url(target, allow_short=False)
        return f"{canonical.split('?')[0]}?p={page}" if page else canonical
    match = re.fullmatch(r"/video/(BV[0-9A-Za-z]{10}|av[0-9]+)/?", parts.path, re.I)
    if host not in VIDEO_HOSTS or not match:
        raise ExportError("仅支持 B 站 /video/BV…、/video/av… 视频链接及其 b23.tv 短链接。")
    video_id = match[1]
    prefix = "BV" if video_id[:2].lower() == "bv" else "av"
    canonical = f"https://www.bilibili.com/video/{prefix}{video_id[2:]}"
    return f"{canonical}?p={page}" if page else canonical


class _QuietLogger:
    """Keep yt-dlp output independent of a terminal in a windowed executable."""

    def __init__(self, cancelled: Cancelled):
        self.cancelled = cancelled

    def debug(self, message):
        _check_cancelled(self.cancelled)

    def warning(self, message):
        _check_cancelled(self.cancelled)

    def error(self, message):
        pass


def _download(url: str, folder: Path, progress: Progress, cancelled: Cancelled) -> tuple[Path, str]:
    try:
        from yt_dlp import YoutubeDL
        from yt_dlp.extractor.bilibili import BiliBiliIE
        from yt_dlp.utils import DownloadError
    except ImportError as exc:
        raise ExportError("缺少 yt-dlp。请安装项目依赖后重试。") from exc

    last_update = 0.0

    def on_progress(status: dict) -> None:
        nonlocal last_update
        _check_cancelled(cancelled)
        now = time.monotonic()
        if status.get("status") == "downloading" and now - last_update >= 0.5:
            last_update = now
            downloaded = status.get("downloaded_bytes") or 0
            total = status.get("total_bytes") or status.get("total_bytes_estimate")
            detail = f"{min(100, downloaded * 100 / total):.0f}%" if total else f"{downloaded / 1048576:.1f} MB"
            progress(f"正在下载音频 {detail}")

    options = {
        "format": "bestaudio/best[acodec!=none]",
        "noplaylist": True,
        "playlistend": 1,
        "outtmpl": os.path.join(str(folder).replace("%", "%%"), "source.%(ext)s"),
        "noprogress": True,
        "quiet": True,
        "logger": _QuietLogger(cancelled),
        "cachedir": False,
        "fixup": "never",
        "socket_timeout": 10,
        "retries": 1,
        "fragment_retries": 1,
        "extractor_retries": 1,
        "progress_hooks": [on_progress],
    }
    try:
        with YoutubeDL(options, auto_init=False) as downloader:
            downloader.add_info_extractor(BiliBiliIE())
            info = downloader.extract_info(url, download=True)
            _check_cancelled(cancelled)
            if not info or "entries" in info:
                raise ExportError("此链接未返回单个视频音轨，请选择普通投稿的视频或具体分 P。")
            media = Path(downloader.prepare_filename(info))
            if not media.is_file():
                raise ExportError("下载完成后未找到媒体文件，请重试。")
            return media, info.get("title") or info.get("id") or "B站音频"
    except DownloadError as exc:
        _check_cancelled(cancelled)
        detail = str(exc).removeprefix("ERROR:").strip().split("\n", 1)[0][:420]
        raise ExportError(f"B 站音频获取失败，请确认视频可公开播放并检查网络。{detail}") from exc


def _transcode(ffmpeg: Path, source: Path, target: Path, bitrate: int, cancelled: Cancelled) -> None:
    command = [
        str(ffmpeg), "-nostdin", "-hide_banner", "-loglevel", "error",
        "-xerror", "-abort_on", "empty_output", "-protocol_whitelist", "file,pipe",
        "-i", str(source), "-map", "0:a:0", "-map_metadata", "-1",
        "-c:a", "libmp3lame", "-ar", "44100", "-ac", "2", "-b:a", f"{bitrate}k", str(target),
    ]
    with subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as process:
        try:
            while True:
                _check_cancelled(cancelled)
                try:
                    _, stderr = process.communicate(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate()
    if process.returncode:
        message = stderr.decode("utf-8", errors="replace").strip()
        if "matches no streams" in message:
            raise ExportError("文件中没有音轨。若音视频分开缓存，请选择音频文件。")
        raise ExportError(f"FFmpeg 转换失败，请确认文件完整且可以播放。{message[-450:]}")


def _file_stem(name: str) -> str:
    stem = re.sub(r"\.mp3$", "", name.strip(), flags=re.I)
    stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", stem)[:100].strip(" .") or "音频"
    if re.match(r"^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]) *(?:\.|$)", stem, re.I):
        stem = "_" + stem
    return stem


def _publish(encoded: Path, folder: Path, stem: str) -> Path:
    # No check-then-replace: two instances may publish the same title at once.
    for number in itertools.count(1):
        suffix = "" if number == 1 else f" ({number})"
        target = folder / f"{stem}{suffix}.mp3"
        try:
            if os.name == "nt":
                encoded.rename(target)  # Windows rename never replaces an existing destination.
            else:
                os.link(encoded, target)  # TemporaryDirectory removes the private link.
            return target
        except FileExistsError:
            continue


def export(
    source: str,
    output_dir: Path,
    bitrate: int = 192,
    name: str = "",
    *,
    progress: Progress = lambda message: None,
    cancelled: Cancelled = lambda: False,
) -> Path:
    """Export one source. A completed file's path is returned after publication."""
    _check_cancelled(cancelled)
    if bitrate not in BITRATES:
        raise ExportError("请选择 128、192、256 或 320 kbps。")
    source = source.strip().strip('"')
    if not source:
        raise ExportError("请输入视频链接或选择本地媒体文件。")
    try:
        url = None
        if "://" in source:
            progress("正在解析 B 站视频链接")
            url = _video_url(source)
        else:
            media = Path(source).expanduser().resolve()
            if not media.is_file():
                raise ExportError("找不到本地媒体文件，请选择具体的音频、视频或缓存文件。")
            title = media.stem
        ffmpeg = _ffmpeg()
        folder = Path(output_dir).expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        _check_cancelled(cancelled)
        with tempfile.TemporaryDirectory(prefix=".blbl-", dir=folder) as temporary:
            working = Path(temporary)
            if url:
                media, title = _download(url, working, progress, cancelled)
            progress("正在转换为 MP3")
            _check_cancelled(cancelled)
            encoded = working / "encoded.mp3"
            _transcode(ffmpeg, media, encoded, bitrate, cancelled)
            _check_cancelled(cancelled)
            return _publish(encoded, folder, _file_stem(name.strip() or title))
    except (OSError, ValueError) as exc:
        raise ExportError(f"无法读取来源或写入 MP3，请检查路径、权限和磁盘空间。{exc}") from exc
