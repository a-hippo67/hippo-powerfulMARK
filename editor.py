#!/usr/bin/env python3
"""powerfulMARK 编辑器：左侧写 .pm，F5 生成 HTML 并在浏览器预览。

需要带 tkinter 的 Python。本机用：
    C:/Users/29328/AppData/Local/Programs/Python/Python314/python.exe editor.py
"""
from __future__ import annotations

import tempfile
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox

from powerfulmark import core
from powerfulmark.tools import ToolRegistry

EXT_DIR = Path(__file__).resolve().parent / "extensions"


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.path: Path | None = None
        self.registry = ToolRegistry(EXT_DIR)
        root.title("powerfulMARK 编辑器")
        root.geometry("1100x760")
        root.minsize(700, 420)

        bar = tk.Frame(root)
        bar.pack(fill="x")
        for text, cmd in (("打开", self.open_file), ("保存", self.save),
                          ("另存为", self.save_as), ("预览 F5", self.preview)):
            tk.Button(bar, text=text, command=cmd).pack(side="left", padx=4, pady=4)

        paned = tk.PanedWindow(root, orient="horizontal", sashwidth=6)
        paned.pack(fill="both", expand=True)
        self.text = tk.Text(paned, wrap="none", undo=True, font=("Consolas", 13))
        paned.add(self.text, stretch=1)
        side = tk.Frame(paned)
        tk.Label(side, text="渲染输出（浏览器）", anchor="w").pack(fill="x")
        self.out = tk.Text(side, wrap="word", font=("Consolas", 11), height=6)
        self.out.pack(fill="both", expand=True)
        paned.add(side, stretch=1)

        self.status = tk.Label(root, text="就绪", anchor="w")
        self.status.pack(fill="x")
        self.text.bind("<Control-s>", lambda e: self.save())
        self.text.bind("<F5>", lambda e: self.preview())

    def say(self, msg: str) -> None:
        self.status.config(text=msg)

    def open_file(self) -> None:
        p = filedialog.askopenfilename(filetypes=[("powerfulMARK", "*.pm *.md *.txt"), ("全部", "*.*")])
        if not p:
            return
        self.path = Path(p)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", self.path.read_text(encoding="utf-8"))
        self.say(f"打开：{self.path}")

    def save(self) -> None:
        if self.path is None:
            self.save_as()
            return
        self.path.write_text(self.text.get("1.0", "end-1c"), encoding="utf-8")
        self.say(f"保存：{self.path}")

    def save_as(self) -> None:
        p = filedialog.asksaveasfilename(defaultextension=".pm", filetypes=[("powerfulMARK", "*.pm")])
        if not p:
            return
        self.path = Path(p)
        self.save()

    def preview(self) -> None:
        self.registry = ToolRegistry(EXT_DIR)  # 重新加载，装上扩展后不用重启
        src = self.text.get("1.0", "end-1c")
        html = core.render_page(src, self.registry.dispatch)
        if self.path:
            out = self.path.with_suffix(".html")
        else:
            out = Path(tempfile.gettempdir()) / "powerfulMARK_preview.html"
        out.write_text(html, encoding="utf-8")
        self.out.delete("1.0", "end")
        self.out.insert("1.0", f"已生成 {out}\n\n" +
                        "\n".join(f"{i+1:>4} | {line}" for i, line in enumerate(src.splitlines())))
        webbrowser.open(out.as_uri())
        self.say(f"预览：{out}")


def main() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
