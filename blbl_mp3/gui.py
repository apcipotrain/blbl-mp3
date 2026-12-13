"""Windows desktop interface for the MP3 exporter."""

import ctypes
import os
import queue
import re
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .core import ExportCancelled, ExportError, export


LINK = re.compile(r"""https?://[^\s<>"“”【】《》，。！？、]+""", re.IGNORECASE)
BG = "#f3f6f5"
INK = "#183735"
MUTED = "#506967"
ACCENT = "#006c70"
FONT = "Microsoft YaHei UI"


def collect_sources(text: str) -> list[str]:
    sources = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        links = LINK.findall(line)
        if links:
            sources.extend(link.rstrip(".,;!?)）]」』") for link in links)
        else:
            sources.append(line.strip('"'))
    return sources


def run_batch(sources: list[str], folder: Path, bitrate: int, name: str,
              stop: threading.Event, events: queue.Queue, *, offset: int = 0) -> None:
    """Send row updates to the UI thread. Each source has its own outcome."""
    for index, source in enumerate(sources):
        if stop.is_set():
            events.put(("row", index, "已取消", "未开始"))
            continue
        filename = name
        if name and (len(sources) > 1 or offset):
            base = name[:-4] if name.lower().endswith(".mp3") else name
            filename = f"{base}-{offset + index + 1:02d}"
        events.put(("row", index, "处理中", "准备导出"))
        last_update = 0.0
        last_detail = ""

        def progress(detail: str) -> None:
            nonlocal last_update, last_detail
            now = time.monotonic()
            if detail != last_detail and (now - last_update >= 0.15 or "%" not in detail):
                events.put(("row", index, "处理中", detail))
                last_update, last_detail = now, detail

        try:
            result = export(source, folder, bitrate, filename, progress=progress,
                            cancelled=stop.is_set)
        except ExportCancelled:
            events.put(("row", index, "已取消", "已停止导出"))
        except ExportError as exc:
            events.put(("row", index, "失败", str(exc)))
        except Exception as exc:
            events.put(("row", index, "失败", f"导出出错：{exc}"))
        else:
            events.put(("row", index, "已完成", str(result)))
    events.put(("done",))


class ExportWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("哔哩 MP3 · 音频导出")
        root.configure(bg=BG)
        icon = Path(__file__).with_name("app.ico")
        if os.name == "nt" and icon.is_file():
            root.iconbitmap(str(icon))
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.running = False
        self.closing = False
        self.controls = []
        self.input_controls = []
        self.pending = []
        self.active_rows = []
        self.finished_in_run = 0
        self.folder = tk.StringVar(value=str(Path.home() / "Music" / "BiliMP3"))
        self.bitrate = tk.StringVar(value="192")
        self.name = tk.StringVar()
        self.status = tk.StringVar(value="等待添加来源")
        self.detail = tk.StringVar(value="选中一项可查看完整来源和导出结果")
        self._style()
        body = ttk.Frame(root, padding=(22, 15))
        body.grid(sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(3, weight=1)
        self._header(body)
        self._source_panel(body)
        self._settings_panel(body)
        self._results_panel(body)
        self._actions(body)
        root.update_idletasks()
        requested = root.winfo_reqheight()
        width = min(max(780, root.winfo_reqwidth()), root.winfo_screenwidth() - 30)
        height = min(requested + 24, root.winfo_screenheight() - 80)
        root.geometry(f"{width}x{height}")
        root.minsize(min(width, 620), min(height, requested - 50))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.sources.focus_set()

    def _style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        self.root.option_add("*Font", (FONT, 10))
        style.configure(".", font=(FONT, 10), background=BG, foreground=INK)
        style.configure("Panel.TFrame", background="white")
        style.configure("Title.TLabel", font=(FONT, 19, "bold"))
        style.configure("Panel.TLabel", background="white")
        style.configure("Section.TLabel", background="white", font=(FONT, 11, "bold"))
        style.configure("Hint.TLabel", foreground=MUTED, font=(FONT, 9))
        style.configure("TButton", padding=(10, 4), background="#e6eeec", borderwidth=0)
        style.map("TButton", background=[("active", "#d4e5e1")])
        style.configure("Go.TButton", background=ACCENT, foreground="white",
                        font=(FONT, 10, "bold"), padding=(18, 6))
        style.map("Go.TButton", background=[("disabled", "#b2c6c4"), ("active", "#00595c")],
                  foreground=[("disabled", "#f5f7f6")])
        style.configure("TEntry", padding=4, fieldbackground="white")
        style.configure("Treeview", rowheight=max(26, round(self.root.winfo_fpixels("21p"))),
                        fieldbackground="white", background="white", borderwidth=0)
        style.map("Treeview", background=[("selected", "#d0e9e2")],
                  foreground=[("selected", INK)])
        style.configure("Treeview.Heading", background="#e8f0ed", relief="flat",
                        font=(FONT, 9, "bold"), padding=(3, 4))

    def _header(self, parent):
        head = ttk.Frame(parent)
        head.grid(row=0, sticky="ew", pady=(0, 12))
        ttk.Label(head, text="哔哩 MP3", style="Title.TLabel").pack(side="left")
        ttk.Label(head, text="将视频或音频导出为 MP3", style="Hint.TLabel").pack(
            side="left", padx=12, anchor="s", pady=4)

    def _source_panel(self, parent):
        pane = ttk.Frame(parent, style="Panel.TFrame", padding=(14, 9))
        pane.grid(row=1, sticky="ew", pady=(0, 7))
        pane.columnconfigure(0, weight=1)
        ttk.Label(pane, text="添加来源（每行一项）", style="Section.TLabel").grid(
            row=0, column=0, sticky="w")
        paste = ttk.Button(pane, text="粘贴并加入", command=self.paste)
        files = ttk.Button(pane, text="添加文件…", command=self.pick_files)
        add = ttk.Button(pane, text="加入队列", command=self.submit_text)
        paste.grid(row=0, column=1, padx=(0, 6))
        files.grid(row=0, column=2, padx=(0, 6))
        add.grid(row=0, column=3)
        box = ttk.Frame(pane)
        box.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(7, 0))
        self.sources = tk.Text(box, height=2, wrap="none", relief="flat", undo=True,
                               font=(FONT, 10), background="#f8faf9", foreground=INK,
                               padx=6, pady=4, highlightthickness=1, highlightcolor=ACCENT,
                               highlightbackground="#c6d6d2")
        bar = ttk.Scrollbar(box, orient="vertical", command=self.sources.yview)
        self.sources.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.sources.pack(fill="both", expand=True)
        self.input_controls.extend((paste, files, add, self.sources))

    def _settings_panel(self, parent):
        pane = ttk.Frame(parent, style="Panel.TFrame", padding=(14, 10))
        pane.grid(row=2, sticky="ew", pady=(0, 7))
        pane.columnconfigure(1, weight=1)
        ttk.Label(pane, text="保存到", style="Panel.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 9))
        folder = ttk.Entry(pane, textvariable=self.folder)
        folder.grid(row=0, column=1, columnspan=3, sticky="ew")
        browse = ttk.Button(pane, text="浏览…", command=self.pick_folder)
        browse.grid(row=0, column=4, padx=(8, 0), sticky="ew")
        ttk.Label(pane, text="文件名", style="Panel.TLabel").grid(row=1, column=0, sticky="w", pady=(8, 0))
        name = ttk.Entry(pane, textvariable=self.name)
        name.grid(row=1, column=1, sticky="ew", pady=(8, 0))
        ttk.Label(pane, text="留空沿用原标题", style="Panel.TLabel").grid(
            row=1, column=2, padx=(6, 18), pady=(8, 0))
        ttk.Label(pane, text="码率 (kbps)", style="Panel.TLabel").grid(
            row=1, column=3, sticky="e", padx=(0, 8), pady=(8, 0))
        self.rate = ttk.Combobox(pane, textvariable=self.bitrate, values=("128", "192", "256", "320"),
                                 width=6, state="readonly")
        self.rate.grid(row=1, column=4, sticky="ew", pady=(8, 0), padx=(8, 0))
        self.controls.extend((folder, browse, name))

    def _results_panel(self, parent):
        pane = ttk.Frame(parent, style="Panel.TFrame", padding=(14, 9))
        pane.grid(row=3, sticky="nsew")
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(1, weight=1)
        head = ttk.Frame(pane, style="Panel.TFrame")
        head.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        ttk.Label(head, text="任务列表", style="Section.TLabel").pack(side="left")
        ttk.Button(head, text="打开保存目录", command=self.open_folder).pack(side="right")
        self.remove_button = ttk.Button(head, text="移除所选待导出项", command=self.remove_pending)
        self.remove_button.pack(side="right", padx=6)
        self.rows = ttk.Treeview(pane, show="headings", selectmode="extended", height=6,
                                 columns=("label", "state", "detail", "source"),
                                 displaycolumns=("label", "state", "detail"))
        for key, title, width, stretch in (("label", "文件名 / 链接", 225, True), ("state", "状态", 78, False),
                                           ("detail", "进度 / 结果", 240, True)):
            self.rows.heading(key, text=title, anchor="w")
            self.rows.column(key, width=width, minwidth=60, stretch=stretch)
        self.rows.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(pane, orient="vertical", command=self.rows.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.rows.configure(yscrollcommand=scroll.set)
        self.rows.tag_configure("失败", foreground="#a23632")
        self.rows.tag_configure("已完成", foreground="#006951")
        self.rows.bind("<<TreeviewSelect>>", lambda _: self.show_detail())
        self.rows.bind("<Double-1>", self.open_result)
        entry = ttk.Entry(pane, textvariable=self.detail, state="readonly", font=(FONT, 9))
        entry.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(5, 0))

    def _actions(self, parent):
        foot = ttk.Frame(parent)
        foot.grid(row=4, sticky="ew", pady=(12, 0))
        ttk.Label(foot, textvariable=self.status).pack(side="left")
        self.start_button = ttk.Button(foot, text="开始导出 MP3", command=self.start, style="Go.TButton")
        self.start_button.pack(side="right")
        self.cancel_button = ttk.Button(foot, text="取消本轮", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="right", padx=8)

    def enqueue(self, sources):
        if not sources or self.closing or (self.running and self.stop.is_set()):
            return
        for source in sources:
            label = source if "://" in source else Path(source).name or source
            row = self.rows.insert("", "end", values=(label, "等待中", "等待导出", source))
            self.pending.append(row)
        if not self.rows.selection():
            self.rows.selection_set(self.pending[0])
        self.update_status()

    def submit_text(self):
        sources = collect_sources(self.sources.get("1.0", "end-1c"))
        if sources:
            self.enqueue(sources)
            self.sources.delete("1.0", "end")

    def remove_pending(self):
        selected = set(self.rows.selection())
        removed = [row for row in self.pending if row in selected]
        if removed:
            self.pending = [row for row in self.pending if row not in selected]
            self.rows.delete(*removed)
            self.show_detail()
            self.update_status()

    def paste(self):
        try:
            self.enqueue(collect_sources(self.root.clipboard_get()))
        except tk.TclError:
            self.status.set("剪贴板中没有文本")

    def pick_files(self):
        files = filedialog.askopenfilenames(parent=self.root, title="添加本地音视频或缓存文件",
                                            filetypes=[("媒体文件", "*.mp4 *.mkv *.webm *.mov *.flv *.blv *.m4s *.m4a *.aac *.mp3 *.wav *.ogg *.flac *.avi"),
                                                       ("所有文件", "*.*")])
        self.enqueue(files)

    def pick_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="选择 MP3 保存目录")
        if folder:
            self.folder.set(folder)

    def open_folder(self):
        path = Path(self.folder.get().strip()).expanduser()
        if not self.folder.get().strip() or not path.is_dir():
            self.status.set("保存目录尚未创建，导出时会自动创建")
            return
        try:
            os.startfile(path)
        except OSError as exc:
            messagebox.showerror("无法打开目录", str(exc), parent=self.root)

    def open_result(self, event):
        item = self.rows.identify_row(event.y)
        if item and self.rows.set(item, "state") == "已完成":
            path = Path(self.rows.set(item, "detail"))
            if path.is_file():
                try:
                    subprocess.Popen(["explorer.exe", "/select,", str(path)])
                except OSError as exc:
                    messagebox.showerror("无法打开导出位置", str(exc), parent=self.root)
            else:
                self.status.set("文件已移动或删除")

    def show_detail(self):
        selected = self.rows.selection()
        if selected:
            row = selected[0]
            self.detail.set(f"{self.rows.set(row, 'source')}  ·  {self.rows.set(row, 'detail')}")
        else:
            self.detail.set("选中一项可查看完整来源和导出结果")

    def start(self):
        if self.running:
            return
        self.submit_text()
        if not self.pending or not self.folder.get().strip():
            self.status.set("请添加待导出的来源" if not self.pending else "请选择保存目录")
            return
        try:
            self.run_folder = Path(self.folder.get().strip()).expanduser().absolute()
        except (OSError, RuntimeError, ValueError):
            self.status.set("保存目录无效，请重新选择")
            return
        self.finished_in_run = 0
        self.stop.clear()
        self._set_running(True)
        self.dispatch_pending()

    def dispatch_pending(self):
        # Only the Tk thread owns row IDs. The worker gets a snapshot; additions
        # arriving before its done event are dispatched by poll on the next pass.
        self.active_rows, self.pending = self.pending, []
        sources = [self.rows.set(row, "source") for row in self.active_rows]
        threading.Thread(target=run_batch, args=(sources, self.run_folder, int(self.bitrate.get()),
                                                 self.name.get().strip(), self.stop, self.events),
                         kwargs={"offset": self.finished_in_run}, daemon=True).start()
        self.update_status()
        self.root.after(80, self.poll)

    def _set_running(self, running):
        self.running = running
        state = "disabled" if running else "normal"
        for control in self.controls:
            control.configure(state=state)
        self.remove_button.configure(state=state)
        for control in self.input_controls:
            control.configure(state="normal")
        self.rate.configure(state="disabled" if running else "readonly")
        self.start_button.configure(state=state)
        self.cancel_button.configure(state="normal" if running else "disabled")

    def update_status(self):
        if self.running:
            total = self.finished_in_run + len(self.active_rows) + len(self.pending)
            self.status.set(f"正在导出，本轮共 {total} 项")
        else:
            states = [self.rows.set(i, "state") for i in self.rows.get_children()]
            self.status.set("  ·  ".join(f"{label} {states.count(label)}" for label in
                                       ("等待中", "已完成", "失败", "已取消") if label in states)
                            or "等待添加来源")

    def poll(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                self.root.after(80, self.poll)
                return
            if event[0] == "done":
                self.finished_in_run += len(self.active_rows)
                self.active_rows = []
                if self.pending and not self.stop.is_set():
                    self.dispatch_pending()
                    return
                self._set_running(False)
                self.update_status()
                if self.closing:
                    self.root.destroy()
                return
            _, index, state, detail = event
            row = self.active_rows[index]
            self.rows.set(row, "state", state)
            self.rows.set(row, "detail", detail)
            self.rows.item(row, tags=(state,))
            if self.rows.selection()[:1] == (row,):
                self.show_detail()

    def cancel(self):
        self.stop.set()
        for row in self.pending:
            self.rows.set(row, "state", "已取消")
            self.rows.set(row, "detail", "未开始")
        self.pending.clear()
        self.show_detail()
        for control in self.input_controls:
            control.configure(state="disabled")
        self.cancel_button.configure(state="disabled")
        self.status.set("正在取消，请稍候…")

    def close(self):
        if not self.running:
            self.root.destroy()
        elif not self.closing and messagebox.askyesno("退出导出", "要取消未完成的任务并退出吗？",
                                                      parent=self.root):
            if self.running:
                self.closing = True
                self.cancel()
            else:
                self.root.destroy()


def main():
    if os.name == "nt":
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    ExportWindow(root)
    root.mainloop()
