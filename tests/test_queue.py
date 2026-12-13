import gc
import tempfile
import threading
import time
import tkinter as tk
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from blbl_mp3 import gui
from blbl_mp3.core import export


class QueueWindowTests(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        root.withdraw()
        self.app = gui.ExportWindow(root)
        self.addCleanup(self.close_window)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.app.folder.set(str(self.folder / "输出"))

    def close_window(self):
        self.app.root.destroy()
        del self.app
        # Finalize Tk objects on their owning thread before the next worker starts.
        gc.collect()

    def finish(self):
        deadline = time.monotonic() + 10
        while self.app.running and time.monotonic() < deadline:
            self.app.root.update()
            time.sleep(0.01)
        self.assertFalse(self.app.running, "the queue did not finish")

    def states(self):
        rows = self.app.rows
        return [rows.set(row, "state") for row in rows.get_children()]

    def wav(self, name):
        path = self.folder / name
        with wave.open(str(path), "wb") as stream:
            stream.setparams((1, 2, 44100, 0, "NONE", ""))
            stream.writeframes(bytes(8820))
        return str(path)

    def test_multiple_picks_live_additions_and_history_with_real_exports(self):
        app = self.app
        first, second, third = [self.wav(f"录音 {i}.wav") for i in range(3)]
        missing = str(self.folder / "缺失.wav")
        with patch.object(gui.filedialog, "askopenfilenames", side_effect=[(first,), (second,)]):
            app.pick_files()
            app.pick_files()
        self.assertEqual(self.states(), ["等待中", "等待中"])
        original_rows = app.rows.get_children()
        app.name.set("课程")
        entered, release = threading.Event(), threading.Event()

        def gated_export(source, *args, **kwargs):
            if source == first:
                entered.set()
                if not release.wait(5):
                    raise RuntimeError("test did not release first task")
            return export(source, *args, **kwargs)

        with patch.object(gui, "export", side_effect=gated_export):
            app.start()
            try:
                self.assertTrue(entered.wait(3))
                with patch.object(app.root, "clipboard_get", return_value=missing):
                    app.paste()
                app.sources.insert("1.0", third)
                app.submit_text()
                self.assertEqual(len(app.rows.get_children()), 4)
                self.assertFalse(app.sources.get("1.0", "end-1c"))
            finally:
                release.set()
            self.finish()
        self.assertEqual(self.states(), ["已完成", "已完成", "失败", "已完成"])
        self.assertEqual(app.rows.get_children()[:2], original_rows)
        self.assertEqual(sorted(p.name for p in Path(app.folder.get()).iterdir()),
                         ["课程-01.mp3", "课程-02.mp3", "课程-04.mp3"])
        failed_row = app.rows.get_children()[2]
        app.rows.selection_set(failed_row)
        app.show_detail()
        self.assertIn(missing, app.detail.get())
        self.assertIn(app.rows.set(failed_row, "detail"), app.detail.get())

        app.name.set("新一轮")
        app.sources.insert("1.0", first)
        app.start()
        self.finish()
        self.assertEqual(self.states(), ["已完成", "已完成", "失败", "已完成", "已完成"])
        self.assertTrue((Path(app.folder.get()) / "新一轮.mp3").is_file())
        self.assertEqual(len(list(Path(app.folder.get()).glob("*.mp3"))), 4)

    def test_late_addition_before_done_event_and_multi_remove(self):
        app = self.app
        app.enqueue(["A", "B", "C"])
        rows = app.rows.get_children()
        app.rows.selection_set(rows[1], rows[2])
        app.remove_pending()
        self.assertEqual(app.rows.get_children(), (rows[0],))
        app.name.set("集")
        calls = []
        first_returned = threading.Event()

        def instant(source, folder, bitrate, name, **kwargs):
            calls.append((source, name))
            first_returned.set()
            return folder / f"{name}.mp3"

        with patch.object(gui, "export", side_effect=instant):
            app.start()
            self.assertTrue(first_returned.wait(3))
            # Tk has not consumed the worker's terminal event yet.
            app.enqueue(["D"])
            self.finish()
        self.assertEqual(calls, [("A", "集"), ("D", "集-02")])
        self.assertEqual(self.states(), ["已完成", "已完成"])

    def test_cancel_includes_newly_added_items_then_accepts_another_round(self):
        app = self.app
        entered = threading.Event()
        calls = []

        def wait_for_cancel(source, *args, **kwargs):
            calls.append(source)
            entered.set()
            if not app.stop.wait(5):
                raise RuntimeError("test did not cancel export")
            raise gui.ExportCancelled()

        with patch.object(gui, "export", side_effect=wait_for_cancel):
            app.enqueue(["A", "B"])
            app.start()
            self.assertTrue(entered.wait(3))
            app.enqueue(["C"])
            app.cancel()
            self.finish()
        self.assertEqual(calls, ["A"])
        self.assertEqual(self.states(), ["已取消"] * 3)
        app.enqueue([self.wav("下一次.wav")])
        app.start()
        self.finish()
        self.assertEqual(self.states(), ["已取消", "已取消", "已取消", "已完成"])
