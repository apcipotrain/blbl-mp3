import io
import queue
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from blbl_mp3.core import ExportCancelled, ExportError, export


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffmpeg = shutil.which("ffmpeg")
        if not cls.ffmpeg:
            raise RuntimeError("请将带有 libmp3lame 的 ffmpeg 加入 PATH，再执行转换测试。")

        fixtures = tempfile.TemporaryDirectory()
        cls.addClassCleanup(fixtures.cleanup)
        root = Path(fixtures.name)
        cls.wav = root / "音频样本.wav"
        cls.video = root / "示例 视频.mp4"
        cls.cache = root / "音轨.m4s"
        cls.silent_video = root / "无音轨.mp4"
        # A self-contained fragmented MP4 audio track, as opposed to a lone DASH segment.
        cls.make_media("-f", "lavfi", "-i", "sine=frequency=520:sample_rate=44100",
                       "-t", "0.6", str(cls.wav))
        cls.make_media("-f", "lavfi", "-i", "color=s=64x64:r=10",
                       "-i", str(cls.wav), "-shortest", "-c:v", "mpeg4", "-c:a", "aac",
                       str(cls.video))
        cls.make_media("-i", str(cls.video), "-vn", "-c:a", "copy",
                       "-movflags", "frag_keyframe+empty_moov", "-f", "mp4", str(cls.cache))
        cls.make_media("-i", str(cls.video), "-an", "-c:v", "copy", str(cls.silent_video))

    @classmethod
    def make_media(cls, *args):
        process = subprocess.run(
            [cls.ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error", *args],
            capture_output=True, timeout=30,
        )
        if process.returncode:
            raise RuntimeError(process.stderr.decode("utf-8", "replace"))

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output_dir = Path(tmp.name) / "导出 目录"
        self.output_dir.mkdir()

    def assert_mp3(self, path, bitrate):
        self.assertEqual(path.suffix.lower(), ".mp3")
        self.assertEqual(path.parent.resolve(), self.output_dir.resolve())
        # Decode every frame. At 8 kHz mono, two bytes represent one PCM sample.
        proc = subprocess.run(
            [self.ffmpeg, "-nostdin", "-hide_banner", "-i", str(path), "-vn",
             "-ar", "8000", "-ac", "1", "-f", "s16le", "pipe:1"],
            capture_output=True, timeout=30,
        )
        info = proc.stderr.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 0, info)
        self.assertRegex(info, rf"Audio:\s+mp3\b[^\r\n]*\b{bitrate} kb/s")
        self.assertAlmostEqual(len(proc.stdout) / (8000 * 2), 0.6, delta=0.10)
        self.assertTrue(any(proc.stdout), "导出的样本为静音")

    def test_video_and_all_supported_bitrates(self):
        for bitrate in (128, 192, 256, 320):
            with self.subTest(bitrate=bitrate):
                path = export(str(self.video), self.output_dir, bitrate, f"测试音质 {bitrate}")
                self.assertEqual(path.stem, f"测试音质 {bitrate}")
                self.assert_mp3(path, bitrate)

    def test_cache_with_audio_uses_original_name(self):
        path = export(str(self.cache), self.output_dir)
        self.assertEqual(path.stem, self.cache.stem)
        self.assert_mp3(path, 192)

    def test_collision_preserves_existing_file(self):
        prior = self.output_dir / "保留.mp3"
        prior.write_bytes(b"previous content")
        fresh = export(str(self.wav), self.output_dir, name="保留")
        self.assertNotEqual(fresh, prior)
        self.assertEqual(prior.read_bytes(), b"previous content")
        self.assert_mp3(fresh, 192)

    def test_video_without_audio_leaves_no_partial_file(self):
        with self.assertRaises(ExportError):
            export(str(self.silent_video), self.output_dir)
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_invalid_bitrate(self):
        with self.assertRaises(ExportError):
            export(str(self.wav), self.output_dir, bitrate=0)
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_cancel_before_start(self):
        with self.assertRaises(ExportCancelled):
            export(str(self.wav), self.output_dir, cancelled=lambda: True)
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_bilibili_download_to_mp3(self):
        from yt_dlp import YoutubeDL
        from yt_dlp.extractor.bilibili import BiliBiliIE
        from yt_dlp.networking import Response

        url = "https://www.bilibili.com/video/BV1xx411c7mD?p=2"
        media_url = "https://media.example.invalid/fixture.m4a"
        fixture = self.cache.read_bytes()
        info = {"id": "BV1xx411c7mD_p2", "title": "测试分集", "formats": [{
            "format_id": "audio", "url": media_url, "vcodec": "none", "acodec": "aac", "ext": "m4a",
        }]}

        def media_response(request):
            self.assertEqual(request.url, media_url)
            return Response(io.BytesIO(fixture), media_url, {"Content-Length": str(len(fixture))})

        # Use the real format selection, downloader, progress hooks and FFmpeg. Supply
        # the extractor result and media bytes locally so this test needs no Bilibili account or network.
        updates = []
        with (patch.object(BiliBiliIE, "_real_extract", return_value=info) as extract_video,
              patch.object(YoutubeDL, "urlopen", side_effect=media_response) as download):
            path = export(url + "&share_source=copy", self.output_dir, progress=updates.append)
            extract_video.assert_called_once_with(url)
            download.assert_called()
        self.assertTrue(any("下载" in status for status in updates))
        self.assertEqual(path.stem, "测试分集")
        self.assert_mp3(path, 192)

    def test_short_link_rejects_redirect_to_unrelated_site(self):
        with patch("blbl_mp3.core._short_link_target", return_value="https://example.invalid/video/av1"):
            with self.assertRaises(ExportError):
                export("https://b23.tv/abc123", self.output_dir)
        self.assertEqual(list(self.output_dir.iterdir()), [])

    def test_batch_finishes_later_item_after_failure(self):
        from blbl_mp3.gui import run_batch

        events = queue.Queue()
        sources = [str(self.silent_video), str(self.wav)]
        run_batch(sources, self.output_dir, 128, "合辑", threading.Event(), events)
        messages = []
        while not events.empty():
            messages.append(events.get_nowait())
        self.assertEqual(messages[-1], ("done",))
        states = {message[1]: message[2] for message in messages if message[0] == "row"}
        self.assertEqual(set(states), {0, 1})
        self.assertNotEqual(states[0], states[1])
        outputs = list(self.output_dir.glob("*.mp3"))
        self.assertEqual(len(outputs), 1)
        self.assertEqual(outputs[0].stem, "合辑-02")
        self.assert_mp3(outputs[0], 128)


class InputTests(unittest.TestCase):
    def test_share_text_and_local_path(self):
        from blbl_mp3.gui import collect_sources

        url = "https://b23.tv/abc123"
        local_path = r"C:\样例 文件\我的 视频.mp4"
        raw = f"【测试视频】 哔哩哔哩 {url}\n\n{local_path}\n"
        self.assertEqual(collect_sources(raw), [url, local_path])


if __name__ == "__main__":
    unittest.main()
