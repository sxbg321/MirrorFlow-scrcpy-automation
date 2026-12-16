"""Presentation layer for the Windows editor. All script values use the original schema."""

import json
import base64
import io
import os
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk, font, messagebox
from PIL import Image, ImageDraw, ImageFont, ImageTk
from translations import english

WHITE = "#ffffff"
INK = "#1b2840"
MUTED = "#63758d"
EDGE = "#e1e7f0"
SOFT = "#f3f6fb"
BLUE = "#385bea"
TINT = "#eaf0ff"
DARK = "#141e31"
FACE = "Microsoft YaHei UI"
FONT = (FACE, -13)
BOLD = (FACE, -13, "bold")
ICON_FACE = "Segoe MDL2 Assets"
GLYPH = {
    "刷新设备": 0xE72C,
    "内嵌投屏": 0xE7F4,
    "独立投屏": 0xE8A7,
    "停止投屏": 0xE71A,
    "设备截图": 0xE722,
    "截图目录": 0xE8B7,
    "打开截图": 0xEB9F,
    "载入模板": 0xE8B9,
    "测试识图": 0xE721,
    "实时投屏": 0xE714,
    "截图取点": 0xE91B,
    "弹出 / 嵌入": 0xE8A7,
    "新建": 0xE710,
    "打开": 0xE8E5,
    "保存": 0xE74E,
    "另存为": 0xE792,
    "上移": 0xE74A,
    "下移": 0xE74B,
    "复制": 0xE8C8,
    "删除": 0xE74D,
    "追加步骤": 0xE710,
    "更新选中行": 0xE70F,
    "离线试跑": 0xE9D9,
    "运行": 0xE768,
    "暂停": 0xE769,
    "继续": 0xE768,
    "停止  F8": 0xE71A,
    "脚本编辑": 0xE943,
    "投屏设置": 0xE7F4,
    "侧栏与脚本": 0xE9E9,
    "设备连接": 0xE8CC,
    "保存设置": 0xE74E,
    "更换工具目录": 0xE8B7,
    "运行日志": 0xE756,
}
COLORS = {
    "normal": (WHITE, INK, EDGE, SOFT),
    "flat": (WHITE, "#3b4e69", WHITE, SOFT),
    "blue": (BLUE, WHITE, BLUE, "#2847d1"),
    "soft": (TINT, BLUE, TINT, "#dce6ff"),
    "run": ("#088763", WHITE, "#088763", "#067756"),
    "stop": ("#ffeff1", "#be364b", "#ffeff1", "#ffdee2"),
    "muted": (SOFT, MUTED, SOFT, "#e8eef9"),
    "active": (WHITE, BLUE, WHITE, SOFT),
}


def box(parent, bg=WHITE, **kw):
    return tk.Frame(parent, bg=bg, **kw)


def divider(parent, vertical=False):
    line = box(parent, EDGE)
    if vertical:
        line.configure(width=1)
        line.pack(side="left", fill="y", padx=12, pady=8)
    else:
        line.configure(height=1)
        line.pack(fill="x")


def badge(code, fg, bg, size=24):
    scale = 4
    n = size * scale
    im = Image.new("RGBA", (n, n))
    pen = ImageDraw.Draw(im)
    pen.rounded_rectangle((0, 0, n - 1, n - 1), n // 4, fill=bg)
    if code:
        face = ImageFont.truetype(
            str(Path(os.environ["WINDIR"]) / "Fonts" / "segmdl2.ttf"), int(n * 0.56)
        )
        a, b, c, d = pen.textbbox((0, 0), chr(code), font=face)
        pen.text(((n - c - a) / 2, (n - b - d) / 2), chr(code), fill=fg, font=face)
    else:
        for x, y, color in ((0.19, 0.28, "#b9cbff"), (0.38, 0.16, WHITE)):
            pen.rounded_rectangle(
                (x * n, y * n, (x + 0.41) * n, (y + 0.56) * n),
                n * 0.08,
                outline=color,
                width=round(n * 0.061),
            )
    return ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS))


class Action(tk.Canvas):
    """Keyboard-accessible flat button with a Windows glyph and a localized label."""

    def __init__(self, parent, key, command, kind="flat", icon=True, height=34, pad=10):
        super().__init__(
            parent,
            bg=parent["bg"],
            height=height,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            takefocus=1,
        )
        self.command = command
        self.key, self.kind, self.icon = key, kind, icon
        self.pad, self.h = pad, height
        self.face = font.Font(self, font=FONT)
        self.hover = False
        self.bind("<Enter>", lambda _: self.highlight(True))
        self.bind("<Leave>", lambda _: self.highlight(False))
        self.bind("<ButtonRelease-1>", self.release)
        self.bind("<space>", self.invoke)
        self.bind("<Return>", self.invoke)
        for event in ("<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda _: self.paint())
        self.label = key
        self.paint()

    def invoke(self, event=None):
        self.command()
        return "break"

    def release(self, event):
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.h:
            self.invoke()

    def highlight(self, value):
        self.hover = value
        self.paint()

    def paint(self, label=None, kind=None):
        if label is not None:
            self.label = label
        if kind:
            self.kind = kind
        bg, fg, border, hot = COLORS[self.kind]
        if self.hover:
            bg = hot
        if str(self.tk.call("focus")) == str(self):
            border = BLUE if bg != BLUE else INK
        code = GLYPH.get(self.key) if self.icon else None
        offset = 21 if code and self.label else 16 if code else 0
        w = self.face.measure(self.label) + offset + 2 * self.pad
        self.configure(width=w)
        self.delete("all")
        if bg != self["bg"] or border != bg:
            im = Image.new("RGB", (w * 3, self.h * 3), self["bg"])
            ImageDraw.Draw(im).rounded_rectangle(
                (1, 1, w * 3 - 2, self.h * 3 - 2),
                radius=20,
                fill=bg,
                outline=border,
                width=3,
            )
            self.photo = ImageTk.PhotoImage(
                im.resize((w, self.h), Image.Resampling.LANCZOS)
            )
            self.create_image(0, 0, anchor="nw", image=self.photo)
        if code:
            self.create_text(
                self.pad + 7,
                self.h // 2,
                text=chr(code),
                font=(ICON_FACE, -14),
                fill=fg,
            )
        self.create_text(
            self.pad + offset,
            self.h // 2,
            anchor="w",
            text=self.label,
            font=self.face,
            fill=fg,
        )


class Choice(ttk.Combobox):
    """Localized display values with stable, non-translated keys."""

    def __init__(self, parent, keys, tr, **opts):
        self.keys_ = list(keys)
        super().__init__(parent, state="readonly", **opts)
        self.translate(tr)

    def get(self):
        i = self.current()
        return self.keys_[i] if i >= 0 else super().get()

    def set(self, key):
        if key in self.keys_:
            self.current(self.keys_.index(key))
        else:
            super().set(key)

    def translate(self, tr):
        key = self.get()
        self["values"] = [tr(k) for k in self.keys_]
        self.set(key)


class Workspace:
    def tr(self, key):
        return english(str(key)) if self.language == "en" else str(key)

    def choose_language(self, code):
        if code == self.language:
            return
        if code not in ("en", "zh"):
            raise ValueError(code)
        self.language = code
        self.refresh_text()
        self.save_preference("language", code, "写入语言设置失败")

    def save_preference(self, key, value, warning):
        try:
            path = self.settings_path
            data = json.loads(path.read_text("utf-8-sig")) if path.exists() else {}
            data[key] = value
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
            )
            tmp.replace(path)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showwarning(self.tr(warning), str(exc), parent=self)
            return False
        return True

    def confirm_live_run(self, message):
        preference = self.vars_cfg["confirm_live_run"]
        if not preference.get():
            return True

        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title(self.tr("运行确认"))
        dialog.transient(self)
        dialog.resizable(False, False)
        dialog.configure(bg=WHITE)
        accepted = False
        remember = tk.BooleanVar(dialog, value=False)

        def accept():
            nonlocal accepted
            accepted = True
            dialog.destroy()

        body = box(dialog, padx=24, pady=20)
        body.pack(fill="both", expand=True)
        tk.Label(
            body,
            text=message,
            bg=WHITE,
            fg=INK,
            font=FONT,
            justify="left",
            wraplength=360,
        ).pack(anchor="w")
        ttk.Checkbutton(body, text=self.tr("以后不再提醒"), variable=remember).pack(
            anchor="w", pady=(14, 0)
        )
        divider(dialog)
        footer = box(dialog, padx=20, pady=12)
        footer.pack(fill="x")
        ttk.Button(footer, text=self.tr("取消"), command=dialog.destroy).pack(
            side="right"
        )
        run = ttk.Button(footer, text=self.tr("确定"), command=accept)
        run.pack(side="right", padx=(0, 8))
        run.bind("<Return>", lambda _: accept())
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = self.winfo_rooty() + (self.winfo_height() - dialog.winfo_reqheight()) // 2
        dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
        dialog.deiconify()
        dialog.wait_visibility()
        dialog.grab_set()
        run.focus_set()
        dialog.wait_window()
        if accepted and remember.get():
            if self.save_preference("confirm_live_run", False, "写入运行确认设置失败"):
                preference.set(False)
        return accepted

    def refresh_text(self):
        self.title(self.tr("镜流 · 安卓投屏与脚本工作台"))
        for widget, key in self.localized:
            if isinstance(widget, Action):
                widget.paint(self.tr(key))
            else:
                widget.configure(text=self.tr(key))
        for code, button in self.languages.items():
            button.paint(kind="soft" if self.language == code else "flat")
        self.op.translate(self.tr)
        self.dock_choice.translate(lambda k: self.tr(self.sides[k]))
        for idx, key in enumerate(self.tabs):
            self.book.tab(idx, text=self.tr(key))
        for col, key in (("#0", "步骤"), ("op", "动作"), ("detail", "参数")):
            self.tree.heading(col, text=self.tr(key), anchor="w")
        self.update_rows()
        self.form()
        self.update_caption()
        self.update_tabs()
        self.update_pause()
        self.refresh_status()
        self.paint_log()
        for rail in [self.rail] + [
            a["rail"] for a in self.sessions.values() if a["rail"]
        ]:
            rail.translate_menu()

    def label(self, p, key, fg=INK, style=FONT, **kw):
        widget = tk.Label(
            p,
            bg=p["bg"],
            fg=fg,
            font=style,
            bd=0,
            padx=0,
            pady=0,
            text=self.tr(key),
            **kw,
        )
        self.localized.append((widget, key))
        return widget

    def button(self, p, key, fn, kind="flat", *, side="left", gap=3, **kw):
        b = Action(p, key, fn, kind, **kw)
        self.localized.append((b, key))
        b.pack(side=side, padx=gap)
        return b

    def line(self, p, h=44, pad=16, bg=WHITE):
        f = box(p, bg, height=h)
        f.pack(fill="x", padx=pad)
        f.pack_propagate(False)
        return f

    def style_ui(self):
        self.geometry(
            f"{min(1320, max(1060, self.winfo_screenwidth() - 60))}x{min(850, max(680, self.winfo_screenheight() - 92))}"
        )
        self.minsize(1060, 680)
        self.configure(bg=SOFT)
        self.option_add("*Font", FONT)
        self.option_add("*TCombobox*Listbox.font", FONT)
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=FONT, background=WHITE, foreground=INK)
        for name in ("TEntry", "TCombobox"):
            st.configure(
                name,
                fieldbackground=WHITE,
                bordercolor="#d4ddeb",
                lightcolor=WHITE,
                darkcolor=WHITE,
                padding=(7, 6),
                arrowsize=13,
                arrowcolor=MUTED,
                insertcolor=INK,
            )
            st.map(
                name,
                fieldbackground=[("readonly", WHITE)],
                bordercolor=[("focus", BLUE), ("active", "#97aeea")],
                selectbackground=[("readonly", WHITE)],
                selectforeground=[("readonly", INK)],
            )
        st.configure(
            "TCheckbutton",
            padding=(0, 2),
            indicatorbackground=WHITE,
            indicatorforeground=BLUE,
        )
        st.map(
            "TCheckbutton",
            background=[("active", WHITE)],
            indicatorbackground=[("selected", TINT)],
        )
        st.configure(
            "TNotebook",
            borderwidth=0,
            tabmargins=0,
            lightcolor=WHITE,
            darkcolor=WHITE,
            bordercolor=WHITE,
        )
        st.layout("TNotebook.Tab", [])
        st.configure(
            "Treeview",
            background=WHITE,
            fieldbackground=WHITE,
            borderwidth=0,
            rowheight=36,
            indent=6,
        )
        st.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        st.configure(
            "Treeview.Heading",
            background=SOFT,
            foreground=MUTED,
            font=(FACE, -12, "bold"),
            borderwidth=0,
            padding=(8, 8),
        )
        st.map("Treeview.Heading", background=[("active", SOFT)])
        st.map(
            "Treeview",
            background=[("selected", "#e5edff")],
            foreground=[("selected", "#2148bf")],
        )
        st.configure(
            "Vertical.TScrollbar",
            background="#cfd8e8",
            borderwidth=0,
            arrowsize=10,
            troughcolor=WHITE,
        )
        self.logo = badge(None, None, BLUE, 34)
        self.iconphoto(True, self.logo)
        self.localized = []
        self.history = []

    def build_workspace(self, fields, defaults, keys):
        self.fields, self.keys_list = fields, keys
        self.style_ui()
        top = self.line(self, 66, 0)
        tk.Label(top, image=self.logo, bg=WHITE, bd=0).pack(side="left", padx=(18, 9))
        tk.Label(
            top, text="MirrorFlow", bg=WHITE, fg=INK, font=("Segoe UI", -21, "bold")
        ).pack(side="left", padx=(0, 5))
        self.languages = {}
        for key, name in (("en", "EN"), ("zh", "中文")):
            b = Action(
                top, name, lambda k=key: self.choose_language(k), height=30, pad=10
            )
            b.pack(side="right", padx=(1, 17 if key == "en" else 1))
            self.languages[key] = b
        divider(top, True)
        self.device = ttk.Combobox(top, state="readonly", width=16)
        self.device.pack(side="left", padx=(0, 4))
        self.device.bind("<<ComboboxSelected>>", self.switch)
        self.button(top, "刷新设备", self.refresh, pad=7)
        divider(top, True)
        self.button(top, "内嵌投屏", lambda: self.mirror(embedded=True), "blue")
        self.button(top, "独立投屏", lambda: self.mirror(embedded=False), "normal")
        self.button(top, "停止投屏", self.end_mirror, pad=6)
        self.open_folder = self.button(top, "截图目录", self.directory, pad=6)
        self.status = tk.StringVar()
        self.status_label = tk.Label(
            top, bg=WHITE, fg=MUTED, font=(FACE, -12), textvariable=self.status
        )
        self.status_label.pack(side="right", padx=(2, 12))
        divider(self)
        main = box(self, SOFT)
        main.pack(fill="both", expand=True, padx=14, pady=14)
        self.zone = box(main, DARK, width=426)
        self.zone.pack(side="left", fill="y", padx=(0, 14))
        self.zone.pack_propagate(False)
        self.rail = box(self.zone, DARK)
        self.rail.pack(side="right", fill="y")
        self.left = box(self.zone)
        self.left.pack(fill="both", expand=True)
        header = self.line(self.left, 52, 8)
        self.still_btn = self.button(header, "截图取点", self.still_view, pad=8, gap=1)
        self.live_btn = self.button(header, "实时投屏", self.live_view, pad=8, gap=1)
        capture = self.button(
            header, "设备截图", self.capture, side="right", pad=7, gap=0
        )
        self.viewer_actions = [self.still_btn, self.live_btn, capture]
        bottom = box(self.left, height=49)
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)
        for key, fn in (
            ("打开截图", self.local),
            ("载入模板", self.template),
            ("测试识图", self.test),
        ):
            item = self.button(bottom, key, fn, pad=4, gap=0, height=32)
            item.pack_configure(expand=True)
            self.viewer_actions.append(item)
        self.left.bind("<Configure>", self.fit_viewer_actions)
        self.caption = tk.Label(
            self.left, bg=DARK, fg="#adbed8", font=(FACE, -12), pady=6
        )
        self.caption.pack(side="bottom", fill="x")
        self.viewer = box(self.left, DARK)
        self.viewer.pack(fill="both", expand=True)
        self.host = box(self.viewer, DARK)
        self.install_host_focus()
        self.cv = tk.Canvas(
            self.viewer, bg=DARK, highlightthickness=0, cursor="crosshair"
        )
        self.cv.place(relwidth=1, relheight=1)
        for event, fn in (
            ("<Configure>", self.draw),
            ("<Button-1>", self.press),
            ("<B1-Motion>", self.drag),
            ("<ButtonRelease-1>", self.release),
        ):
            self.cv.bind(event, fn)
        pane = box(main, SOFT)
        pane.pack(fill="both", expand=True)
        self.make_log(pane)
        card = box(pane, highlightthickness=1, highlightbackground=EDGE)
        card.pack(fill="both", expand=True)
        nav = self.line(card, 49, 10)
        self.tabs = ["脚本编辑", "投屏设置", "侧栏与脚本", "设备连接"]
        self.tab_buttons = []
        for idx, key in enumerate(self.tabs):
            section = box(nav)
            section.pack(side="left", fill="y", padx=3)
            bottom = box(section, height=3)
            bottom.pack(side="bottom", fill="x")
            b = self.button(
                section, key, lambda i=idx: self.book.select(i), pad=9, gap=0
            )
            self.tab_buttons.append((b, bottom))
        divider(card)
        self.book = ttk.Notebook(card)
        self.book.pack(fill="both", expand=True)
        right = box(self.book)
        self.book.add(right)
        self.settings()
        self.book.bind("<<NotebookTabChanged>>", self.update_tabs)
        self.make_editor(right, defaults)
        self.build_rail(self.rail)
        self.layout_rail()
        main.bind("<Configure>", self.reflow)
        self.refresh_text()
        self.log("打开截图开始取点，或刷新设备后启动投屏。")

    def fit_viewer_actions(self, event):
        for b in self.viewer_actions:
            b.icon = event.width >= 351
            b.pad = 2 if event.width < 300 else 4 if event.width < 380 else 8
            b.paint()

    def reflow(self, event):
        if event.width < 1160:
            self.open_folder.pack_forget()
        elif not self.open_folder.winfo_manager():
            self.open_folder.pack(side="left", padx=3)
        width = min(590, max(412, min(int(event.width * 0.355), event.width - 640)))
        if self.zone.cget("width") != width:
            self.zone.configure(width=width)
        self.tree_style.configure(
            "Treeview", rowheight=32 if event.height < 680 else 36
        )
        extra = max(0, min(7, (event.height - 585) // 22))
        for widget, base in self.setting_lines:
            widget.configure(height=base + extra)
        self.log_body.configure(height=2 if event.height < 640 else 3)

    def update_tabs(self, *args):
        idx = self.book.index("current")
        for n, (b, mark) in enumerate(self.tab_buttons):
            b.paint(kind="active" if n == idx else "flat")
            mark.configure(bg=BLUE if n == idx else WHITE)

    def refresh_status(self):
        a = self.sessions.get(self.device.get())
        key = (
            "未投屏"
            if not a
            else "连接中"
            if not a["hwnd"]
            else "已嵌入"
            if a["inside"]
            else "已弹出"
        )
        new = "●  " + self.tr(key)
        if new != self.status.get():
            self.status.set(new)
            self.status_label.configure(fg="#008762" if a else MUTED)

    def update_caption(self):
        self.still_btn.paint(kind="flat" if self.active_view else "soft")
        self.live_btn.paint(kind="soft" if self.active_view else "flat")
        if self.active_view:
            label = self.device.get() + "   ·   " + self.tr("点击画面输入")
        elif self.im is not None:
            label = self.tr("截图取点") + f"   ·   {self.im.width} × {self.im.height}"
        else:
            label = self.tr("截图工作区")
        self.caption.configure(text=label)

    def make_log(self, pane):
        self.log_panel = box(pane, highlightthickness=1, highlightbackground=EDGE)
        self.log_panel.pack(side="bottom", fill="x", pady=(10, 0))
        row = self.line(self.log_panel, 32, 12)
        self.log_button = self.button(
            row, "运行日志", self.toggle_log, height=27, pad=3, gap=0
        )
        self.chevron = tk.Label(
            row,
            text=chr(0xE70D),
            bg=WHITE,
            fg=MUTED,
            font=(ICON_FACE, -11),
            cursor="hand2",
        )
        self.chevron.pack(side="left")
        self.chevron.bind("<Button-1>", lambda _: self.toggle_log())
        self.button(
            row, "清空", self.clear_log, side="right", height=26, icon=False, pad=4
        )
        self.log_body = self.console = tk.Text(
            self.log_panel,
            height=3,
            relief="flat",
            bg=WHITE,
            fg="#40516c",
            bd=0,
            font=(FACE, -12),
            padx=16,
            pady=4,
            state="disabled",
            wrap="none",
        )
        self.console.tag_configure(
            "stamp", foreground="#8190a7", font=("Consolas", -12)
        )
        self.console.pack(fill="x", pady=(0, 3))
        self.log_open = True

    def toggle_log(self):
        self.log_open = not self.log_open
        if self.log_open:
            self.console.pack(fill="x", pady=(0, 3))
        else:
            self.console.pack_forget()
        self.chevron.configure(text=chr(0xE70D if self.log_open else 0xE70E))

    def clear_log(self):
        self.history.clear()
        self.paint_log()

    def paint_log(self, append=False):
        self.console.configure(state="normal")
        if not append:
            self.console.delete("1.0", "end")
        for stamp, msg, device in self.history[-1:] if append else self.history:
            if self.console.compare("end-1c", ">", "1.0"):
                self.console.insert("end", "\n")
            self.console.insert("end", stamp + "   ", "stamp")
            self.console.insert("end", (device + "  " if device else "") + self.tr(msg))
        self.console.see("end")
        self.console.configure(state="disabled")

    def log(self, s, device=""):
        self.history.append((time.strftime("%H:%M:%S"), str(s), device))
        if len(self.history) > 400:
            del self.history[:100]
            self.paint_log()
        else:
            self.paint_log(True)

    def make_editor(self, p, defaults):
        head = self.line(p, 54, 15)
        tk.Label(head, bg=WHITE, fg=BLUE, font=(ICON_FACE, -17), text=chr(0xE8A5)).pack(
            side="left", padx=(2, 8)
        )
        for label, fn in (
            ("另存为", lambda: self.save(True)),
            ("保存", self.save),
            ("打开", self.load),
            ("新建", self.new),
        ):
            self.button(
                head,
                label,
                fn,
                "soft" if label == "保存" else "flat",
                side="right",
                pad=8,
            )
        self.info = tk.Label(
            head, bg=WHITE, font=(FACE, -15, "bold"), fg=INK, anchor="w"
        )
        self.info.pack(side="left", fill="x", expand=True)
        controls = box(p)
        controls.pack(side="bottom", fill="x")
        move = self.line(controls, 42, 12)
        for name, fn in (
            ("上移", lambda: self.move(-1)),
            ("下移", lambda: self.move(1)),
            ("复制", lambda: self.edit("copy")),
            ("删除", lambda: self.edit("del")),
        ):
            self.button(move, name, fn, height=30, pad=6, gap=1)
        self.label(move, "排序后请核对跳转行号", MUTED, (FACE, -12)).pack(
            side="right", padx=6
        )
        divider(controls)
        line = self.line(controls, 49)
        self.label(line, "步骤设置", INK, (FACE, -14, "bold")).pack(side="left")
        self.button(line, "追加步骤", lambda: self.edit("add"), "blue", side="right")
        self.button(
            line, "更新选中行", lambda: self.edit("update"), "normal", side="right"
        )
        line = self.line(controls, 71)
        first = box(line)
        first.pack(side="left", fill="y", padx=(0, 12))
        self.label(first, "动作", MUTED, (FACE, -12)).pack(anchor="w", pady=(0, 5))
        self.op = Choice(first, list(self.fields), self.tr, width=15)
        self.op.current(0)
        self.op.pack()
        self.op.bind("<<ComboboxSelected>>", self.form)
        self.params = box(line)
        self.params.pack(side="left", fill="both", expand=True)
        self.vars = {k: tk.StringVar(value=v) for k, v in defaults.items()}
        divider(controls)
        line = self.line(controls, 57)
        self.label(line, "轮数", INK, BOLD).pack(side="left", padx=(0, 8))
        self.loops = ttk.Entry(line, width=4, justify="center")
        self.loops.insert(0, "1")
        self.loops.pack(side="left")
        self.loops.bind("<KeyRelease>", lambda e: setattr(self, "dirty", True))
        self.label(line, "0 为无限", MUTED, (FACE, -12)).pack(side="left", padx=8)
        self.button(line, "停止  F8", self.stop.set, "stop", side="right")
        self.pause_btn = self.button(
            line, "暂停", self.toggle_pause, "normal", side="right"
        )
        self.button(line, "运行", lambda: self.run(False), "run", side="right", pad=18)
        self.button(line, "离线试跑", lambda: self.run(True), "normal", side="right")
        table = box(p, highlightthickness=1, highlightbackground=EDGE)
        table.pack(fill="both", expand=True, padx=16)
        self.tree_style = ttk.Style(self)
        self.tree = ttk.Treeview(
            table,
            columns=("op", "detail"),
            show="tree headings",
            selectmode="browse",
            height=2,
        )
        for name, width in (("#0", 85), ("op", 126), ("detail", 240)):
            self.tree.column(
                name, width=width, minwidth=65, stretch=name == "detail", anchor="w"
            )
        self.tree.tag_configure("odd", background="#f9fbfe")
        self.tree.bind("<<TreeviewSelect>>", self.select)
        scrollbar = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)

        def scroll(start, end):
            if float(start) > 0 or float(end) < 1:
                scrollbar.pack(side="right", fill="y", before=self.tree)
            else:
                scrollbar.pack_forget()
            scrollbar.set(start, end)

        self.tree.configure(yscrollcommand=scroll)
        self.tree.pack(fill="both", expand=True)
        self.empty = box(table)
        self.empty_mark = badge(0xE943, BLUE, TINT, 36)
        tk.Label(self.empty, bg=WHITE, image=self.empty_mark).pack()
        self.label(self.empty, "脚本中还没有步骤", INK, (FACE, -15, "bold")).pack(
            pady=(6, 4)
        )
        self.label(
            self.empty, "选择下方的动作，设置参数后点击「追加步骤」", MUTED
        ).pack()
        self.step_icons = {
            k: badge(code, fg, bg, 23)
            for k, code, fg, bg in [
                ("等待", 0xE823, "#94631e", "#fff3d6"),
                ("点击", 0xE815, BLUE, TINT),
                ("滑动", 0xE8DF, BLUE, TINT),
                ("找图点击", 0xE721, "#00836b", "#d8f6eb"),
                ("判断图片", 0xEB9F, "#7e4ce1", "#eee7ff"),
                ("跳转", 0xE8AB, "#7e4ce1", "#eee7ff"),
                ("结束", 0xE71A, "#b34c58", "#ffe9ec"),
                ("按键", 0xE765, BLUE, TINT),
            ]
        }

    def update_pause(self):
        self.pause_btn.key = "继续" if self.paused.is_set() else "暂停"
        self.pause_btn.paint(self.tr(self.pause_btn.key))

    def form(self, *args):
        for child in self.params.winfo_children():
            child.destroy()
        fields = self.fields[self.op.get()]
        for i in range(5):
            self.params.columnconfigure(
                i,
                weight=int(i < len(fields)),
                uniform="field" if i < len(fields) else "",
            )
        if not fields:
            tk.Label(
                self.params, text=self.tr("该动作无需设置参数"), bg=WHITE, fg=MUTED
            ).pack(anchor="w", pady=26)
        for i, k in enumerate(fields):
            cell = box(self.params)
            cell.grid(
                row=0,
                column=i,
                sticky="nsew",
                padx=(0, 8 if i < len(fields) - 1 else 0),
            )
            tk.Label(
                cell,
                text=self.tr(k),
                fg=MUTED,
                bg=WHITE,
                font=(FACE, -12),
                bd=0,
                padx=0,
                pady=0,
            ).pack(anchor="w", pady=(0, 5))
            if k == "图片":
                w = tk.Label(
                    cell,
                    text=self.tr("请在左侧框选"),
                    fg=MUTED,
                    bg=SOFT,
                    font=(FACE, -12),
                    width=1,
                    pady=7,
                )
                if self.data:
                    im = Image.open(io.BytesIO(base64.b64decode(self.data)))
                    im.thumbnail((98, 30))
                    self.thumb = ImageTk.PhotoImage(im)
                    w.configure(image=self.thumb, width=0, pady=0)
            elif k == "未找到":
                w = Choice(
                    cell,
                    ["下一步", "结束"] + [str(i + 1) for i in range(len(self.rows))],
                    self.tr,
                    width=2,
                )
                w.set(self.vars[k].get())
                w.bind(
                    "<<ComboboxSelected>>",
                    lambda e: self.vars["未找到"].set(e.widget.get()),
                )
            elif k == "键名":
                w = Choice(cell, self.keys_list, self.key_label, width=5)
                w.set(self.vars[k].get())
                w.bind(
                    "<<ComboboxSelected>>",
                    lambda e: self.vars["键名"].set(e.widget.get()),
                )
            else:
                w = ttk.Entry(cell, textvariable=self.vars[k], width=2)
            w.pack(fill="x")

    def summary(self, r):
        op = r["动作"]
        if op in ("找图点击", "判断图片"):
            return f"{self.tr('阈值')} {r['阈值']}   ·   {r['超时ms']} ms   ·   {self.tr('未找到')} → {self.tr(r['未找到'])}"
        if op == "等待":
            return str(r["时长ms"]) + " ms"
        if op == "滑动":
            return f"({r['X']}, {r['Y']})   →   ({r['终点X']}, {r['终点Y']})   ·   {r['时长ms']} ms"
        if op == "点击":
            return f"({r['X']}, {r['Y']})"
        if op == "跳转":
            return f"→  {self.tr('步骤')} {r['目标']}"
        return self.key_label(r.get("键名", "—"))

    def key_label(self, key):
        return self.tr({"WAKEUP": "电源亮屏", "SLEEP": "电源息屏"}.get(key, key))

    def update_rows(self):
        if self.rows:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.55, anchor="center")
        for j, r in enumerate(self.rows):
            key = str(j)
            if not self.tree.exists(key):
                self.tree.insert("", "end", iid=key)
            self.tree.item(
                key,
                text=f"   {j + 1:02}",
                image=self.step_icons[r["动作"]],
                values=(self.tr(r["动作"]), self.summary(r)),
                tags=("odd" if j % 2 else "even",),
            )
        self.info.configure(
            text=("* " if self.dirty else "")
            + (self.path.name if self.path else self.tr("未命名"))
        )

    def render(self, i=None):
        self.tree.delete(*self.tree.get_children())
        self.update_rows()
        if i is not None and self.rows:
            key = str(min(i, len(self.rows) - 1))
            self.tree.selection_set(key)
            self.tree.see(key)

    def settings(self):
        self.setting_lines = []
        v = self.vars_cfg

        def setting_line(w, height):
            r = self.line(w, height, 0)
            self.setting_lines.append((r, height))
            return r

        def page(title):
            w = box(self.book, padx=20, pady=6)
            self.book.add(w, text=self.tr(title))
            return w

        def row(w):
            return setting_line(w, 38)

        def action(r, text, fn):
            self.button(
                r,
                text,
                fn,
                "blue"
                if text in ("保存设置", "连接", "批量运行当前脚本")
                else "normal",
                pad=9,
                height=31,
                gap=3,
            )

        def columns(r):
            for i in range(2):
                r.columnconfigure(i, weight=1, uniform="pair")
            r.rowconfigure(0, weight=1)
            r.grid_propagate(False)

        def fields(w, *pairs):
            r = row(w)
            columns(r)
            for i, (k, label) in enumerate(pairs):
                cell = box(r)
                cell.grid(
                    row=0,
                    column=i,
                    columnspan=3 - len(pairs),
                    sticky="ew",
                    padx=(0, 16 if i == 0 and len(pairs) == 2 else 0),
                )
                self.label(cell, label, MUTED, width=14, anchor="w").pack(side="left")
                opts = {
                    "video_codec": ["h264", "h265", "av1"],
                    "audio_codec": ["opus", "aac", "flac", "raw"],
                    "shortcut_mod": ["lalt", "ralt", "lsuper", "rsuper"],
                }.get(k)
                if k == "dock_side":
                    self.sides = {"auto": "自动靠边", "left": "左侧", "right": "右侧"}
                    item = self.dock_choice = Choice(
                        cell, self.sides, lambda key: self.tr(self.sides[key]), width=5
                    )
                    item.set(v[k].get())
                    item.bind(
                        "<<ComboboxSelected>>",
                        lambda e: v["dock_side"].set(e.widget.get()),
                    )
                else:
                    item = (
                        ttk.Combobox(cell, textvariable=v[k], values=opts, width=5)
                        if opts
                        else ttk.Entry(cell, textvariable=v[k], width=5)
                    )
                item.pack(side="left", fill="x", expand=True)

        def checks(w, *pairs):
            for i, (k, label) in enumerate(pairs):
                if i % 2 == 0:
                    r = setting_line(w, 26)
                    columns(r)
                check = ttk.Checkbutton(r, text=self.tr(label), variable=v[k])
                self.localized.append((check, label))
                check.grid(row=0, column=i % 2, sticky="w")

        def heading(w, title):
            r = setting_line(w, 36)
            box(r, BLUE, width=3, height=15).pack(side="left", padx=(0, 8))
            self.label(r, title, INK, (FACE, -15, "bold")).pack(side="left")

        def footer(w):
            r = setting_line(w, 46)
            action(r, "保存设置", self.save_config)
            self.label(
                r, "画面与窗口参数在下次启动投屏时生效", MUTED, (FACE, -12)
            ).pack(side="left", padx=10)

        w = page("投屏设置")
        heading(w, "画面与声音")
        fields(w, ("max_size", "最大尺寸"), ("max_fps", "帧率上限"))
        fields(w, ("video_codec", "视频编码"), ("video_bit_rate", "视频码率"))
        fields(w, ("audio_codec", "音频编码"), ("shortcut_mod", "快捷修饰键"))
        checks(
            w,
            ("audio", "转发设备音频"),
            ("stay_awake", "充电时保持唤醒"),
            ("turn_screen_off", "投屏时熄灭手机屏幕"),
            ("show_touches", "显示触摸位置"),
            ("power_off_on_close", "关闭投屏后熄屏"),
            ("disable_screensaver", "阻止电脑屏保"),
        )
        heading(w, "启动与窗口")
        fields(
            w,
            ("scrcpy_window_width", "最大初始宽度"),
            ("scrcpy_window_height", "最大初始高度"),
        )
        checks(
            w,
            ("embedded", "默认嵌入工作台"),
            ("close_scrcpy_on_exit", "退出时关闭投屏"),
            ("fullscreen", "启动全屏（优先弹出）"),
            ("window_borderless", "弹出窗口无边框"),
            ("scrcpy_always_on_top", "弹出投屏置顶"),
            ("always_on_top", "弹出侧栏置顶"),
        )
        footer(w)
        w = page("侧栏与脚本")
        heading(w, "投屏侧栏")
        fields(w, ("dock_side", "停靠方向"), ("toolbar_width", "宽度 px"))
        fields(w, ("toolbar_gap", "间距 px"), ("toolbar_margin", "边距 px"))
        fields(w, ("track_interval_ms", "跟随间隔 ms"))
        heading(w, "截图与运行")
        fields(w, ("screenshot_dir", "截图目录"))
        checks(
            w,
            ("bot_observe_only", "仅识别，不发送脚本操作"),
            ("confirm_live_run", "单设备运行前确认"),
        )
        heading(w, "高级参数")
        fields(w, ("extra_scrcpy_args", "附加参数"))
        r = row(w)
        action(r, "更换工具目录", self.tools)
        self.tool_label = ttk.Label(r, text=str(self.folder), foreground=MUTED)
        self.tool_label.pack(side="left", padx=8)
        footer(w)
        w = page("设备连接")
        heading(w, "USB 与无线调试")
        fields(w, ("wifi_address", "地址 IP:端口"), ("tcpip_port", "默认端口"))
        r = row(w)
        for title, key in [
            ("读取 IP", "ip"),
            ("开启端口", "tcpip"),
            ("连接", "connect"),
            ("断开", "disconnect"),
            ("重启 ADB", "restart"),
        ]:
            action(r, title, lambda k=key: self.network(k))
        fields(w, ("pair_address", "配对 IP:端口"))
        r = row(w)
        self.label(r, "配对码", MUTED, width=14, anchor="w").pack(side="left")
        self.pin = ttk.Entry(r, show="*", width=14)
        self.pin.pack(side="left")
        action(r, "无线配对", lambda: self.network("pair"))
        action(r, "保存设置", self.save_config)
        heading(w, "多设备投屏   ·   可多选")
        self.devices = tk.Listbox(
            w,
            selectmode="multiple",
            height=4,
            exportselection=False,
            relief="flat",
            font=(FACE, -15),
            bg=SOFT,
            fg=INK,
            selectbackground=TINT,
            selectforeground=BLUE,
            highlightthickness=1,
            highlightbackground=EDGE,
        )
        self.devices.pack(fill="x")
        r = row(w)
        action(r, "刷新设备", self.refresh)
        action(r, "全选", lambda: self.devices.selection_set(0, "end"))
        action(r, "批量投屏", lambda: self.batch(True))
        action(r, "批量关闭", lambda: self.batch(False))
        r = row(w)
        action(r, "批量运行当前脚本", self.run_group)
        action(r, "暂停 / 继续", self.toggle_pause)
        action(r, "全部停止", self.stop.set)
        self.label(
            w, "顶部设备选择决定当前画面、脚本和截图的目标。", MUTED, (FACE, -12)
        ).pack(anchor="w", pady=8)
