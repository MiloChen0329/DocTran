"""Tkinter GUI for local DocTran conversions."""

from __future__ import annotations

import copy
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from doctran.cli import ConversionError, convert
from doctran.settings import load_settings, save_settings

OUTPUT_FORMATS: dict[str, tuple[str, ...]] = {
    ".pdf": (".md",),
    ".docx": (".md",),
    ".pptx": (".md",),
    ".xlsx": (".md",),
    ".md": (".pdf", ".docx", ".pptx", ".xlsx", ".dxf", ".dwg"),
    ".dxf": (".md", ".dxf", ".dwg"),
    ".dwg": (".md", ".dxf"),
}


class DocTranApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.source = tk.StringVar()
        self.output = tk.StringVar()
        self.output_format = tk.StringVar()
        self.status = tk.StringVar(value="請選擇來源檔案。")
        try:
            self.settings = load_settings()
        except ValueError as error:
            self.settings = load_settings_default_safe()
            messagebox.showwarning("設定無法載入", str(error))
        self._build_ui()

    def _build_ui(self) -> None:
        self.root.title("DocTran 文件與 CAD 轉換器")
        self.root.minsize(680, 260)
        self.root.resizable(True, False)

        frame = ttk.Frame(self.root, padding=18)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="DocTran", font=("TkDefaultFont", 17, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 16)
        )
        ttk.Label(frame, text="來源檔案").grid(row=1, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(frame, textvariable=self.source, state="readonly").grid(
            row=1, column=1, sticky="ew"
        )
        ttk.Button(frame, text="瀏覽…", command=self.choose_source).grid(
            row=1, column=2, padx=(8, 0)
        )

        ttk.Label(frame, text="輸出格式").grid(
            row=2, column=0, sticky="w", padx=(0, 10), pady=(12, 0)
        )
        self.format_box = ttk.Combobox(
            frame, textvariable=self.output_format, state="disabled", width=10
        )
        self.format_box.grid(row=2, column=1, sticky="w", pady=(12, 0))
        self.format_box.bind("<<ComboboxSelected>>", self._format_changed)

        ttk.Label(frame, text="輸出位置").grid(
            row=3, column=0, sticky="w", padx=(0, 10), pady=(12, 0)
        )
        ttk.Entry(frame, textvariable=self.output).grid(
            row=3, column=1, sticky="ew", pady=(12, 0)
        )
        ttk.Button(frame, text="另存為…", command=self.choose_output).grid(
            row=3, column=2, padx=(8, 0), pady=(12, 0)
        )

        self.convert_button = ttk.Button(
            frame, text="開始轉換", command=self.start_conversion, state="disabled"
        )
        self.convert_button.grid(row=4, column=0, columnspan=3, pady=(20, 8))
        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(row=5, column=0, columnspan=3, sticky="ew")
        ttk.Label(frame, textvariable=self.status).grid(
            row=6, column=0, columnspan=3, sticky="w", pady=(10, 0)
        )
        ttk.Button(frame, text="設定…", command=self.open_settings).grid(
            row=7, column=2, sticky="e", pady=(10, 0)
        )

    def choose_source(self) -> None:
        selected = filedialog.askopenfilename(
            title="選擇來源檔案",
            filetypes=[("支援的文件與 CAD", "*.pdf *.docx *.pptx *.xlsx *.md *.dxf *.dwg")],
            initialdir=self.settings["gui"]["default_input_directory"] or None,
        )
        if not selected:
            return
        path = Path(selected)
        formats = OUTPUT_FORMATS.get(path.suffix.lower())
        if not formats:
            messagebox.showerror("不支援的格式", f"不支援來源格式：{path.suffix}")
            return
        self.source.set(str(path))
        self.output_format.set(formats[0])
        self.format_box.configure(values=formats, state="readonly")
        self._set_default_output(path, formats[0])
        self.convert_button.configure(state="normal")
        self.status.set("已選擇來源檔案，請確認輸出位置。")

    def _format_changed(self, _event: object | None = None) -> None:
        source = Path(self.source.get())
        extension = self.output_format.get()
        self._set_default_output(source, extension)

    def _set_default_output(self, source: Path, extension: str) -> None:
        directory = self.settings["conversion"]["default_output_directory"]
        parent = Path(directory) if directory else source.parent
        self.output.set(str(parent / f"{source.stem}{extension}"))

    def choose_output(self) -> None:
        source = Path(self.source.get()) if self.source.get() else Path("output")
        extension = self.output_format.get() or ".md"
        selected = filedialog.asksaveasfilename(
            title="選擇輸出位置",
            initialdir=str(source.parent),
            initialfile=f"{source.stem}{extension}",
            defaultextension=extension,
            filetypes=[(f"{extension[1:].upper()} 檔案", f"*{extension}")],
        )
        if selected:
            self.output.set(selected)

    def start_conversion(self) -> None:
        try:
            source = Path(self.source.get()).resolve()
            output = Path(self.output.get()).resolve()
            if not source.is_file():
                raise ConversionError("請選擇有效的來源檔案。")
            if source == output:
                raise ConversionError("來源與輸出路徑不得相同。")
        except (ConversionError, OSError) as error:
            messagebox.showerror("無法轉換", str(error))
            return

        self.convert_button.configure(state="disabled")
        self.format_box.configure(state="disabled")
        self.progress.start(10)
        self.status.set("轉換中，請稍候…")
        threading.Thread(
            target=self._convert_in_background,
            args=(source, output),
            daemon=True,
        ).start()

    def _convert_in_background(self, source: Path, output: Path) -> None:
        try:
            convert(source, output)
        except (ConversionError, OSError, subprocess.SubprocessError) as error:
            self.root.after(0, self._conversion_failed, str(error))
        except Exception as error:
            self.root.after(0, self._conversion_failed, f"未預期的轉換錯誤：{error}")
        else:
            self.root.after(0, self._conversion_succeeded, output)

    def _conversion_failed(self, detail: str) -> None:
        self.progress.stop()
        self.convert_button.configure(state="normal")
        self.format_box.configure(state="readonly")
        self.status.set("轉換失敗。")
        messagebox.showerror("轉換失敗", detail)

    def _conversion_succeeded(self, output: Path) -> None:
        self.progress.stop()
        self.convert_button.configure(state="normal")
        self.format_box.configure(state="readonly")
        self.status.set(f"已完成：{output}")
        messagebox.showinfo("轉換完成", f"輸出已建立：\n{output}")

    def open_settings(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("DocTran 設定")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        entries: dict[tuple[str, str], tk.StringVar] = {}
        fields = (
            ("Pandoc 路徑", "tools", "pandoc"),
            ("PDF engine", "tools", "pdf_engine"),
            ("dwg2dxf 路徑", "tools", "dwg2dxf"),
            ("dxf2dwg 路徑", "tools", "dxf2dwg"),
            ("預設輸出目錄", "conversion", "default_output_directory"),
            ("Markdown 編碼", "conversion", "markdown_encoding"),
            ("預設輸入目錄", "gui", "default_input_directory"),
        )
        for row, (label, section, key) in enumerate(fields):
            variable = tk.StringVar(value=str(self.settings[section][key]))
            entries[(section, key)] = variable
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4, padx=(0, 10))
            ttk.Entry(frame, textvariable=variable, width=52).grid(row=row, column=1, sticky="ew", pady=4)

        def save() -> None:
            for (section, key), variable in entries.items():
                self.settings[section][key] = variable.get().strip()
            try:
                save_settings(self.settings)
            except OSError as error:
                messagebox.showerror("無法儲存設定", str(error), parent=window)
                return
            self.status.set("設定已儲存，下一次轉換立即生效。")
            window.destroy()

        ttk.Button(frame, text="儲存", command=save).grid(row=len(fields), column=1, sticky="e", pady=(12, 0))


def load_settings_default_safe() -> dict:
    from doctran.settings import DEFAULT_SETTINGS
    return copy.deepcopy(DEFAULT_SETTINGS)


def main() -> None:
    root = tk.Tk()
    DocTranApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
