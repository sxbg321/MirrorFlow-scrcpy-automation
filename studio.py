import base64
import ctypes
import io
import json
import os
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
import tkinter as tk
import uuid
from ctypes import wintypes as W
from pathlib import Path
from tkinter import filedialog as fd
from tkinter import messagebox as mb
from tkinter import ttk

import cv2
import numpy as np
from PIL import Image, ImageTk
from bundled_tools import discover, has_tools, portable_path, selected_folder
from workspace_ui import Workspace

HOME = (
    Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
)
try:
    TOOLS = discover(HOME)
except (OSError, ValueError) as error:
    mb.showerror(
        "MirrorFlow",
        "请将程序放在可写目录中，关闭正在使用的投屏工具后重试。\n"
        "Use a writable folder, close any running mirror tools and try again.\n\n"
        + str(error),
    )
    raise SystemExit(1)


ui = ctypes.windll.user32
ui.FindWindowW.restype = W.HWND
ui.SetParent.restype = W.HWND
ui.GetParent.restype = W.HWND
ui.GetForegroundWindow.restype = W.HWND
ui.GetWindow.restype = ui.GetAncestor.restype = W.HWND
ui.GetFocus.restype = ui.SetFocus.restype = W.HWND
set_window_long = getattr(ui, "SetWindowLongPtrW", ui.SetWindowLongW)
set_window_long.argtypes = [W.HWND, ctypes.c_int, ctypes.c_ssize_t]
set_window_long.restype = ctypes.c_ssize_t
controls = ctypes.windll.comctl32
HostProc = ctypes.WINFUNCTYPE(
    ctypes.c_ssize_t,
    W.HWND,
    W.UINT,
    W.WPARAM,
    W.LPARAM,
    ctypes.c_size_t,
    ctypes.c_size_t,
)
controls.DefSubclassProc.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
controls.DefSubclassProc.restype = ctypes.c_ssize_t
controls.SetWindowSubclass.argtypes = [
    W.HWND,
    HostProc,
    ctypes.c_size_t,
    ctypes.c_size_t,
]
controls.RemoveWindowSubclass.argtypes = [W.HWND, HostProc, ctypes.c_size_t]
CONFIG = HOME / "MirrorFlow.json"
BASE = dict(
    max_size=1920,
    max_fps=60,
    video_codec="h264",
    video_bit_rate="8M",
    audio=False,
    audio_codec="opus",
    stay_awake=False,
    turn_screen_off=False,
    show_touches=False,
    scrcpy_always_on_top=False,
    fullscreen=False,
    window_borderless=False,
    disable_screensaver=False,
    power_off_on_close=False,
    shortcut_mod="lalt",
    tcpip_port=5555,
    wifi_address="",
    pair_address="",
    always_on_top=False,
    close_scrcpy_on_exit=True,
    toolbar_width=56,
    toolbar_gap=5,
    toolbar_margin=6,
    track_interval_ms=100,
    dock_side="auto",
    scrcpy_window_width=540,
    scrcpy_window_height=960,
    screenshot_dir="screenshots",
    extra_scrcpy_args=[],
    bot_observe_only=False,
    confirm_live_run=True,
    embedded=True,
)


def command(folder, serial, title, c):
    args = [str(folder / "scrcpy.exe"), "--serial", serial, "--window-title=" + title]
    # Give scrcpy one axis so the initial client area matches the video.
    axis = (
        "scrcpy_window_height" if c["scrcpy_window_height"] else "scrcpy_window_width"
    )
    for key in (
        "max_size",
        "max_fps",
        "video_codec",
        "video_bit_rate",
        "shortcut_mod",
        axis,
    ):
        if c[key]:
            args.append(
                "--" + key.removeprefix("scrcpy_").replace("_", "-") + "=" + str(c[key])
            )
    args.append("--audio-codec=" + c["audio_codec"] if c["audio"] else "--no-audio")
    for key in (
        "stay_awake",
        "turn_screen_off",
        "show_touches",
        "scrcpy_always_on_top",
        "fullscreen",
        "window_borderless",
        "disable_screensaver",
        "power_off_on_close",
    ):
        if c[key]:
            args.append("--" + key.removeprefix("scrcpy_").replace("_", "-"))
    return args + [
        x for x in c["extra_scrcpy_args"] if x != "--no-window-aspect-ratio-lock"
    ]


def post_shortcut(a, key, shift=False):
    """Send SDL keyboard messages to this scrcpy process only, never to global input."""
    h = W.HWND(a["hwnd"])
    pid = W.DWORD()
    ui.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if not h.value or pid.value != a["proc"].pid or a["proc"].poll() is not None:
        raise RuntimeError("投屏窗口已关闭")
    # VK, set-1 scan code, extended flag. SDL reads the scan code from lParam.
    modifiers = {
        "lalt": (18, 0x38, 0),
        "ralt": (18, 0x38, 1),
        "lctrl": (17, 0x1D, 0),
        "rctrl": (17, 0x1D, 1),
        "lsuper": (91, 0x5B, 1),
        "rsuper": (92, 0x5C, 1),
    }
    sequence = [modifiers[m] for m in a["cfg"]["shortcut_mod"].split(",")[0].split("+")]
    if shift:
        sequence.append((16, 0x2A, 0))
    sequence.append(
        (ord(key), {"O": 0x18, "W": 0x11, "F": 0x21, "R": 0x13, "N": 0x31}[key], 0)
    )
    pressed = []
    try:
        for vk, scan, extended in sequence:
            flags = 1 | (scan << 16) | (extended << 24)
            if not ui.PostMessageW(h, 0x100, vk, W.LPARAM(flags)):
                raise RuntimeError("投屏窗口未接收快捷键")
            pressed.append((vk, flags))
    finally:
        for vk, flags in reversed(pressed):
            ui.PostMessageW(h, 0x101, vk, W.LPARAM(flags | 0xC0000000))


def fit_video(video, bounds):
    w, h = video
    limits = [limit / side for limit, side in zip(bounds, video) if limit > 0]
    scale = min(limits, default=1)
    return max(1, round(w * scale)), max(1, round(h * scale))


def client_size(h):
    rect = W.RECT()
    ui.GetClientRect(h, ctypes.byref(rect))
    return rect.right, rect.bottom


def sync_video_size(a):
    # Observe changes to scrcpy's decoded video size, including phone rotation.
    try:
        length = a["log"].stat().st_size
        if length == a.get("log_bytes"):
            return
        with a["log"].open("rb") as stream:
            stream.seek(max(0, length - 16384))
            data = stream.read()
        a["log_bytes"] = length
    except OSError:
        return
    frames = re.findall(rb"Texture:\s*(\d+)x(\d+)", data)
    if not frames:
        return
    video = tuple(map(int, frames[-1]))
    if min(video) > 0 and video != a.get("video"):
        a["video"] = video
        a["fit"] = True


def fit_window(a, restore=False):
    h = W.HWND(a["hwnd"])
    if a["inside"] or a["full"] or ui.IsIconic(h) or ui.IsZoomed(h):
        return
    cfg = a["cfg"]
    rect = W.RECT()
    cw, ch = client_size(h)
    if min(cw, ch) <= 0:
        return
    video = a.get("video") or a.get("original_client") or (cw, ch)
    bounds = a.get("floating_client") if restore else None
    if not bounds:
        # scrcpy uses device pixels, while Tk may be DPI-virtualized by Windows.
        scale = ui.GetDpiForSystem() / (ui.GetDpiForWindow(h) or 96)
        bounds = tuple(
            round(cfg[k] * scale)
            for k in ("scrcpy_window_width", "scrcpy_window_height")
        )
        if not any(bounds):
            bounds = a.get("original_client", (cw, ch))
    width, height = fit_video(video, bounds)
    # The first resize after SetParent can restore the non-client frame itself.
    for _ in range(2):
        cw, ch = client_size(h)
        if (width, height) == (cw, ch) or min(cw, ch) <= 0:
            break
        ui.GetWindowRect(h, ctypes.byref(rect))
        frame_w = rect.right - rect.left - cw
        frame_h = rect.bottom - rect.top - ch
        ui.SetWindowPos(h, 0, 0, 0, width + frame_w, height + frame_h, 0x16)
    a["fit"] = False


class Projection:
    def init_projection(self):
        self.sessions = {}
        self.active_view = False
        self.config_live = BASE.copy()
        for path in (self.folder / "config.json", CONFIG):
            if not path.exists():
                continue
            try:
                raw = json.loads(path.read_text("utf-8-sig"))
                if path == CONFIG and raw.get("language") in ("zh", "en"):
                    self.language = raw["language"]
                for k, v in BASE.items():
                    if type(raw.get(k)) is type(v):
                        self.config_live[k] = raw[k]
                if path == CONFIG:
                    self.folder = selected_folder(HOME, self.folder, raw)
            except Exception as e:
                mb.showwarning(self.tr("配置读取失败"), self.tr(e))
        self.vars_cfg = {}
        for k, v in self.config_live.items():
            if type(v) is bool:
                self.vars_cfg[k] = tk.BooleanVar(value=v)
            else:
                self.vars_cfg[k] = tk.StringVar(
                    value=shlex.join(v) if type(v) is list else v
                )

    def values(self):
        c = {}
        for k, d in BASE.items():
            x = self.vars_cfg[k].get()
            if type(d) is int:
                if not x.isdigit() or not 0 <= int(x) <= 65535:
                    raise ValueError(k + " 数值无效")
                x = int(x)
            if type(d) is list:
                x = shlex.split(x)
                if any(
                    a.split("=")[0]
                    in ("--serial", "-s", "--window-title", "--no-window", "--no-video")
                    for a in x
                ):
                    raise ValueError("附加参数不能更改投屏目标或隐藏窗口")
            c[k] = x
        if (
            not 40 <= c["toolbar_width"] <= 110
            or not 40 <= c["track_interval_ms"] <= 2000
        ):
            raise ValueError("侧栏宽度 40–110，跟随间隔 40–2000 ms")
        if (
            c["dock_side"] not in ("auto", "left", "right")
            or max(c["toolbar_gap"], c["toolbar_margin"]) > 80
        ):
            raise ValueError("请检查停靠方向、边距和间距")
        if not c["tcpip_port"]:
            raise ValueError("端口必须大于 0")
        return c

    def save_config(self):
        c = self.values()
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                dict(
                    c,
                    folder=portable_path(HOME, self.folder),
                    custom_tools=self.folder != TOOLS,
                    language=self.language,
                ),
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf8",
        )
        tmp.replace(CONFIG)
        self.config_live = c
        self.layout_rail()
        self.log("已保存至 " + str(CONFIG))

    def background(self, fn, done):
        def work():
            try:
                result = fn()
                self.events.put(lambda: done(result))
            except Exception as e:
                self.events.put(lambda s=str(e): self.log("操作失败  " + s))

        threading.Thread(target=work, daemon=True).start()

    def network(self, k):
        c = self.values()
        f = self.folder
        port = str(c["tcpip_port"])
        if k == "restart":
            if self.sessions or self.busy:
                raise ValueError("请先停止投屏和脚本")
            if not mb.askyesno(
                self.tr("重启 ADB"), self.tr("将断开本机全部 ADB 会话，继续？")
            ):
                return
            return self.background(
                lambda: (adb(f, "kill-server"), adb(f, "start-server")),
                lambda _: self.refresh(),
            )
        if k in ("ip", "tcpip"):
            serial = self.target()[1]
            if k == "ip":

                def ip(raw):
                    r = re.search(rb"inet (\d+\.\d+\.\d+\.\d+)", raw)
                    if not r:
                        raise ValueError("没有找到无线网卡地址")
                    self.vars_cfg["wifi_address"].set(r[1].decode() + ":" + port)

                return self.background(
                    lambda: adb(
                        f, "-s", serial, "shell", "ip", "-4", "addr", "show", "wlan0"
                    ),
                    ip,
                )
            args = ["-s", serial, "tcpip", port]
        else:
            addr = c["pair_address" if k == "pair" else "wifi_address"].strip()
            if ":" not in addr and k != "pair":
                addr += ":" + port
            if (
                not re.fullmatch(r"[a-zA-Z0-9.][\w.-]*:\d{1,5}", addr)
                or not 0 < int(addr.split(":")[1]) < 65536
            ):
                raise ValueError("请填写有效的 IP:端口")
            args = [k, addr]
            if k == "pair":
                code = self.pin.get().strip()
                if not re.fullmatch("[0-9]{6}", code):
                    raise ValueError("请输入六位配对码")
                self.pin.delete(0, "end")
                args.append(code)
        self.background(
            lambda: adb(f, *args),
            lambda raw: (
                self.log(raw.decode(errors="replace").strip()),
                self.refresh(),
            ),
        )

    def directory(self, show=True):
        path = HOME / self.vars_cfg["screenshot_dir"].get()
        path.mkdir(parents=True, exist_ok=True)
        if show:
            os.startfile(str(path))
        return path

    def save_shot(self, im):
        path = self.directory(False) / (
            time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:5] + ".png"
        )
        im.save(path)
        self.log("截图已保存  " + str(path))

    def layout_rail(self):
        c = self.config_live
        self.rail.pack_forget()
        a = self.sessions.get(self.device.get())
        if a and a["hwnd"] and not a["inside"]:
            return
        self.rail.pack(
            before=self.left,
            side="left" if c["dock_side"] == "left" else "right",
            fill="y",
            padx=(0, c["toolbar_gap"])
            if c["dock_side"] == "left"
            else (c["toolbar_gap"], 0),
        )
        self.rail.configure(width=c["toolbar_width"])
        self.rail.pack_propagate(False)

    def build_rail(self, parent, serial=None):
        def call(fn):
            if serial:
                if fn == self.stop.set or fn == self.toggle_pause:
                    if self.running == serial or serial in self.group:
                        return fn()
                    return self.log("这台设备没有运行脚本")
                if self.running and self.running not in ("batch", serial):
                    return self.log("请先停止另一台设备的脚本")
                self.device.set(serial)
                self.switch()
            fn()

        actions = [
            ("运行", lambda: self.run(False)),
            ("暂停", self.toggle_pause),
            ("停止", self.stop.set),
            ("截图", self.capture),
            ("音量+", lambda: self.key("VOLUME_UP")),
            ("音量−", lambda: self.key("VOLUME_DOWN")),
            ("静音", lambda: self.key("VOLUME_MUTE")),
            ("电源", lambda: self.key("POWER")),
            ("熄亮屏", lambda: self.shortcut("O")),
            ("返回", lambda: self.key("BACK")),
            ("主页", lambda: self.key("HOME")),
            ("最近", lambda: self.key("APP_SWITCH")),
            ("旋转", lambda: self.shortcut("R")),
            ("通知", lambda: self.shortcut("N")),
            ("全屏", lambda: self.shortcut("F")),
            ("嵌入" if serial else "弹出", self.detach),
            ("工作台", self.front),
            ("关闭", self.end_mirror),
        ]
        self.icon_rail(parent, serial, dict(actions), call)

    def icon_rail(self, s, d, actions, call):
        s.configure(bg="#1c2940", highlightthickness=1, highlightbackground="#1c2940")
        icons = [
            ("运行", 0xE768),
            ("暂停", 0xE769),
            ("停止", 0xE71A),
            ("音量+", 0xE995),
            ("音量−", 0xE994),
            ("静音", 0xE74F),
            ("电源", 0xE7E8),
            ("返回", 0xE72B),
            ("主页", 0xE80F),
            ("最近", 0xE8A7),
            ("熄亮屏", 0xE706),
            ("旋转", 0xE7AD),
            ("通知", 0xE70D),
            ("全屏", 0xE740),
            ("截图", 0xE722),
            ("更多", 0xE712),
        ]
        if not d:
            icons.insert(-1, ("弹出", 0xE8A7))
        tips = {
            "运行": "运行当前脚本",
            "暂停": "暂停 / 继续脚本",
            "停止": "停止脚本",
            "最近": "最近任务",
            "熄亮屏": "关闭 / 点亮实体屏幕",
            "通知": "展开通知栏",
            "截图": "截图并保存",
            "更多": "更多操作",
        }
        menu = tk.Menu(
            s, tearoff=False, bg="#1c2940", fg="white", activebackground="#375571"
        )
        for label, desc in [
            ("工作台", "打开脚本工作台"),
            ("嵌入" if d else "弹出", "嵌入工作台" if d else "弹出 / 嵌入"),
            ("关闭", "关闭此投屏"),
        ]:
            menu.add_command(
                label=self.tr(desc), command=lambda k=label: invoke(k, None)
            )
        menu.insert_command(2, label="打开截图目录", command=self.directory)
        menu.insert_command(
            2, label="适配画面比例", command=lambda: call(lambda: self.shortcut("W"))
        )

        def translate_menu():
            clear()
            for i, key in enumerate(
                (
                    "打开脚本工作台",
                    "嵌入工作台" if d else "弹出 / 嵌入",
                    "适配画面比例",
                    "打开截图目录",
                    "关闭此投屏",
                )
            ):
                menu.entryconfigure(i, label=self.tr(key))

        s.translate_menu = translate_menu
        s.tip = None
        s.timer = None

        def clear(*_):
            if s.timer:
                s.after_cancel(s.timer)
            s.timer = None
            if s.tip:
                s.tip.destroy()
            s.tip = None

        def popup(x, y):
            clear()
            menu.tk_popup(x, y)

        def invoke(label, b):
            clear()
            if label == "更多":
                return popup(b.winfo_rootx(), b.winfo_rooty())
            if (
                label == "运行"
                and (self.running == d or d in self.group)
                and self.paused.is_set()
            ):
                return self.toggle_pause()
            if label == "运行":
                self.front()
            call(actions[label])
            if label == "嵌入":
                self.front()

        def enter(b, label):
            clear()
            b.configure(bg="#354966")

            def show():
                s.timer = None
                if not s.winfo_viewable():
                    return
                w = s.tip = tk.Toplevel(s)
                w.withdraw()
                w.overrideredirect(True)
                w.attributes("-topmost", True)
                tk.Label(
                    w,
                    text=self.tr(tips.get(label, label)),
                    bg="#111419",
                    fg="#f1f5fa",
                    padx=9,
                    pady=4,
                ).pack()
                w.update_idletasks()
                x = b.winfo_rootx() - w.winfo_reqwidth() - 8
                if x < 0 or (not d and self.config_live["dock_side"] == "left"):
                    x = b.winfo_rootx() + b.winfo_width() + 8
                w.geometry(f"+{x}+{b.winfo_rooty()}")
                w.deiconify()

            s.timer = s.after(390, show)

        # Windows may hide an owned popup synchronously during a native call.
        # Run tooltip cleanup from our Tk event loop instead of WM_SHOWWINDOW.
        s.clear_tip = clear
        s.bind("<Button-3>", lambda e: popup(e.x_root, e.y_root))
        s.buttons = {}
        for label, code in icons:
            b = tk.Button(
                s,
                text=chr(code),
                font=("Segoe MDL2 Assets", -19),
                bg="#1c2940",
                fg={"运行": "#61e1be", "停止": "#ffa5af"}.get(label, "#e5edfa"),
                activebackground="#385bea",
                activeforeground="white",
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=0,
                pady=0,
                cursor="hand2",
                takefocus=False,
            )
            b.configure(command=lambda k=label, w=b: invoke(k, w))
            b.bind("<Enter>", lambda e, k=label, w=b: enter(w, k))
            b.bind("<Leave>", lambda e, w=b: (clear(), w.configure(bg="#1c2940")))
            s.buttons[label] = b
        lines = [tk.Frame(s, bg="#3a4b64") for _ in range(2)]

        def arrange(e):
            if e.widget != s:
                return
            gap = 4 if e.height >= 600 else 2
            pad = max(3, e.width // 10)
            step = (e.height - 8 - 4 * gap) / len(icons)
            font = (
                "Segoe MDL2 Assets",
                -max(11, min(23, int(step * 0.52), int(e.width * 0.41))),
            )
            offset = 3
            for i, b in enumerate(s.buttons.values()):
                if i in (3, 11):
                    lines[int(i == 11)].place(
                        x=pad + 3,
                        y=round(offset + i * step + gap / 2),
                        width=e.width - 2 * pad - 6,
                        height=1,
                    )
                    offset += 2 * gap
                b.configure(font=font)
                b.place(
                    x=pad - 1,
                    y=round(offset + i * step),
                    width=e.width - 2 * pad,
                    height=max(10, int(step) - gap),
                )

        s.bind("<Configure>", arrange)
        translate_menu()

    def front(self):
        self.deiconify()
        self.lift()
        self.focus_force()
        self.book.select(0)

    def key(self, key):
        f, d = self.target()
        self.background(
            lambda: adb(f, "-s", d, "shell", "input", "keyevent", key), lambda _: None
        )

    def shortcut(self, key):
        serial = self.target()[1]
        a = self.sessions.get(serial)
        if not a or not a["hwnd"]:
            return self.log("请先启动投屏")
        if key == "F" and a["inside"]:
            self.embed(serial, False)
        if a["inside"]:
            self.live_view()
        post_shortcut(a, key, shift=key == "O" and a["dark"])
        if key == "O":
            a["dark"] = not a["dark"]
        if key == "F":
            a["full"] = not a["full"]

    def batch(self, start):
        ids = [self.devices.get(i) for i in self.devices.curselection()]
        if not ids:
            return self.log("请先选择设备")
        if not self.device.get():
            self.device.set(ids[0])
        for d in ids:
            if start:
                self.mirror(d)
            else:
                self.end_mirror(d)

    def run_group(self):
        ids = [self.devices.get(i) for i in self.devices.curselection()]
        if not ids or not self.rows or self.busy:
            return self.log("请先选择设备、添加步骤并结束当前任务")
        rows, size, loops = self.rows.copy(), self.size, int(self.loops.get())
        check(rows, size, loops)
        observe = self.vars_cfg["bot_observe_only"].get()
        mode = "仅识别" if observe else "执行触控与按键"
        if not mb.askokcancel(
            self.tr("批量运行"),
            self.tr("{mode}，共 {steps} 步，轮数 {loops}。F8 全部停止。\n").format(
                mode=self.tr(mode), steps=len(rows), loops=loops or self.tr("无限")
            )
            + "\n".join(ids),
        ):
            return
        self.running = "batch"
        self.group = set(ids)
        folder = self.folder

        def one(d):
            def log(s):
                self.events.put(lambda: self.log(s, device=d))

            def capture():
                return Image.open(
                    io.BytesIO(adb(folder, "-s", d, "exec-out", "screencap", "-p"))
                ).convert("RGB")

            def send(*args):
                if not observe:
                    adb(folder, "-s", d, "shell", "input", *args)

            try:
                execute(
                    rows, size, loops, capture, send, log, self.stop, False, self.paused
                )
            except Exception as e:
                log(str(e))
            finally:
                log("已结束")

        def group():
            threads = [
                threading.Thread(target=one, args=(d,), daemon=True) for d in ids
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self.job(group, lambda _: self.log("批量任务结束"))

    def mirror(self, serial=None, embedded=None):
        serial = serial or self.target()[1]
        if serial in self.sessions:
            a = self.sessions[serial]
            if embedded is not None:
                a["cfg"]["embedded"] = embedded
                if a["hwnd"] and a["inside"] != embedded:
                    self.embed(serial, embedded)
            if a["inside"]:
                self.live_view()
            elif a["hwnd"]:
                h = W.HWND(a["hwnd"])
                if ui.IsIconic(h):
                    ui.ShowWindowAsync(h, 9)
                ui.SetForegroundWindow(h)
            return
        c = self.values()
        if embedded is not None:
            c["embedded"] = embedded
            c["fullscreen"] = False
            if not embedded:
                c["window_borderless"] = False
        title = "MirrorFlow · " + serial + " · " + uuid.uuid4().hex[:6]
        args = command(self.folder, serial, title, c)
        log = HOME / ("scrcpy-" + re.sub(r"[^\w.-]", "_", serial) + ".log")
        with log.open("wb") as out:
            if getattr(sys, "frozen", False):
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            try:
                proc = subprocess.Popen(
                    args,
                    cwd=self.folder,
                    env=dict(
                        os.environ,
                        ADB=str(self.folder / "adb.exe"),
                        SCRCPY_SERVER_PATH=str(self.folder / "scrcpy-server"),
                    ),
                    stdout=out,
                    stderr=out,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            finally:
                if getattr(sys, "frozen", False):
                    ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)
        self.sessions[serial] = dict(
            proc=proc,
            title=title,
            cfg=c,
            hwnd=None,
            inside=False,
            rail=None,
            dark=c["turn_screen_off"],
            full=c["fullscreen"],
            log=log,
            start=time.monotonic(),
        )
        self.log("正在投屏  " + serial)

    def end_mirror(self, serial=None):
        serial = serial or self.device.get()
        a = self.sessions.get(serial)
        if not a:
            return
        if self.running == serial or serial in self.group:
            self.stop.set()
        if a["hwnd"]:
            if a["inside"]:
                self.embed(serial, False)
            ui.PostMessageW(W.HWND(a["hwnd"]), 16, 0, 0)
        elif a["proc"].poll() is None:
            a["proc"].terminate()
        if a["rail"]:
            a["rail"].destroy()
        self.sessions.pop(serial, None)
        if serial == self.device.get():
            self.still_view()

    def switch(self, *args):
        d = self.device.get()
        if self.running and self.running not in ("offline", "batch", d):
            self.device.set(self.running)
            return self.log("运行时已锁定目标设备")
        a = self.sessions.get(d)
        self.layout_rail()
        if a and a["inside"]:
            self.live_view()
        else:
            self.still_view()

    def install_host_focus(self):
        # SDL is a native child in another process. Its clicks bypass Tk bindings.
        self._input_target = None
        focus_message = 0x8000 + 51  # WM_APP + 51, private to the host frame

        @HostProc
        def host_proc(hwnd, msg, wp, lp, subclass_id, data):
            host = W.HWND(hwnd)
            if msg == 0x210 and (wp & 0xFFFF) in (0x201, 0x204, 0x207):
                # WM_PARENTNOTIFY: finish mouse activation before assigning focus.
                if self._input_target:
                    ui.PostMessageW(
                        host, focus_message, W.WPARAM(self._input_target), 0
                    )
            elif msg == focus_message:
                self.focus_video(host, wp)
                return 0
            elif msg == 0x82:  # WM_NCDESTROY
                controls.RemoveWindowSubclass(host, self._host_proc, subclass_id)
            return controls.DefSubclassProc(host, msg, wp, lp)

        self._host_proc = host_proc
        if not controls.SetWindowSubclass(
            W.HWND(self.host.winfo_id()), host_proc, 1, 0
        ):
            raise ctypes.WinError()
        self.bind("<ButtonPress-1>", self.focus_editor, add="+")

    def focus_video(self, host, target):
        video = W.HWND(target)
        if (
            target == self._input_target
            and ui.GetParent(video) == host.value
            and ui.IsWindowVisible(video)
            and ui.GetForegroundWindow() in (target, ui.GetAncestor(host, 2))
        ):
            ui.SetFocus(video)

    def focus_editor(self, event=None):
        if self._input_target and ui.GetFocus() == self._input_target:
            ui.SetFocus(W.HWND(self.winfo_id()))
            if event and isinstance(
                event.widget, (tk.Entry, ttk.Entry, tk.Text, tk.Spinbox)
            ):
                event.widget.focus_set()

    def still_view(self):
        self.focus_editor()
        self._input_target = None
        self.active_view = False
        self.host.place_forget()
        self.cv.place(relwidth=1, relheight=1)
        self.update_caption()
        self.draw()

    def live_view(self):
        a = self.sessions.get(self.device.get())
        if not a:
            return self.mirror()
        if not a["hwnd"]:
            return
        if not a["inside"]:
            return self.embed(self.device.get(), True)
        self.active_view = True
        self.cv.place_forget()
        self.host.place(relwidth=1, relheight=1)
        self.update_caption()
        self.resize_live(a)
        self._input_target = a["hwnd"]
        self.after_idle(self.focus_video, W.HWND(self.host.winfo_id()), a["hwnd"])

    def resize_live(self, a):
        w, h = self.viewer.winfo_width(), self.viewer.winfo_height()
        handle = W.HWND(a["hwnd"])
        rect = W.RECT()
        ui.GetWindowRect(handle, ctypes.byref(rect))
        if (rect.right - rect.left, rect.bottom - rect.top) != (w, h):
            ui.MoveWindow(handle, 0, 0, w, h, True)

    def detach(self):
        d = self.target()[1]
        a = self.sessions.get(d)
        if a and a["hwnd"]:
            self.embed(d, not a["inside"])
        else:
            self.log("请先启动投屏")

    def embed(self, d, inside):
        a = self.sessions[d]
        if not a["hwnd"] or inside == a["inside"]:
            return
        h = W.HWND(a["hwnd"])
        if inside:
            if a["full"]:
                self.shortcut("F")
                if not a["full"]:
                    self.after(
                        350,
                        lambda: self.sessions.get(d) is a
                        and self.device.get() == d
                        and self.embed(d, True),
                    )
                return
            for other, b in self.sessions.items():
                if b["inside"]:
                    self.embed(other, False)
            if a.get("was_floating") and not ui.IsIconic(h) and not ui.IsZoomed(h):
                a["floating_client"] = client_size(h)
            a["style"] = ui.GetWindowLongW(h, -16)
            parent = W.HWND(self.host.winfo_id())
            if a["rail"]:
                a["rail"].clear_tip()
                bar = ui.GetParent(W.HWND(a["rail"].winfo_id()))
                set_window_long(W.HWND(bar), -8, 0)
                a["rail"].withdraw()
            ui.SetWindowLongW(h, -16, (a["style"] & ~0x80CF0000) | 0x40000000)
            ui.SetParent(h, parent)
            if ui.GetParent(h) != parent.value:
                ui.SetWindowLongW(h, -16, a["style"])
                return self.log("Windows 未允许嵌入，已保留弹出投屏")
            a["inside"] = True
            ui.SetWindowPos(
                h, 0, 0, 0, self.viewer.winfo_width(), self.viewer.winfo_height(), 0x70
            )
            self.live_view()
        else:
            self.focus_editor()
            self._input_target = None
            ui.SetParent(h, None)
            ui.SetWindowLongW(h, -16, a["style"])
            c = a["cfg"]
            ui.SetWindowPos(
                h,
                -1 if c["scrcpy_always_on_top"] else -2,
                65,
                25,
                c["scrcpy_window_width"] or 480,
                c["scrcpy_window_height"] or 800,
                0x60,
            )
            a["inside"] = False
            # Windows applies the restored SDL frame asynchronously across processes.
            a["restore_at"] = time.monotonic() + 0.08
            if d == self.device.get():
                self.still_view()

    def floating(self, d, a):
        h = W.HWND(a["hwnd"])
        a["was_floating"] = True
        if "restore_at" in a:
            if time.monotonic() >= a["restore_at"]:
                a.pop("restore_at")
                fit_window(a, restore=True)
        elif a.get("fit"):
            fit_window(a)
        if not ui.IsWindowVisible(h) or ui.IsIconic(h):
            if a["rail"]:
                a["rail"].clear_tip()
                a["rail"].withdraw()
            return
        if not a["rail"]:
            s = a["rail"] = tk.Toplevel(self)
            s.withdraw()
            s.overrideredirect(True)
            s.configure(bg="#172b42")
            self.build_rail(s, d)
        s = a["rail"]
        state = (self.running == d or d in self.group, self.paused.is_set())
        if a.get("icon_state") != state:
            a["icon_state"] = state
            active, paused = state
            s.buttons["运行"].configure(
                fg="#70e4ca" if active and not paused else "#e5edfa"
            )
            s.buttons["暂停"].configure(
                fg=("#ffcd77" if paused else "#e5edfa") if active else "#8495af"
            )
            s.buttons["停止"].configure(fg="#ff9088" if active else "#8495af")
        c = self.config_live
        rect = W.RECT()
        ui.GetWindowRect(h, ctypes.byref(rect))

        class Monitor(ctypes.Structure):
            _fields_ = [
                ("size", W.DWORD),
                ("bounds", W.RECT),
                ("area", W.RECT),
                ("flags", W.DWORD),
            ]

        info = Monitor()
        info.size = ctypes.sizeof(info)
        ui.MonitorFromWindow.restype = W.HANDLE
        ui.GetMonitorInfoW(W.HANDLE(ui.MonitorFromWindow(h, 2)), ctypes.byref(info))
        area = info.area
        gap, margin, width = c["toolbar_gap"], c["toolbar_margin"], c["toolbar_width"]
        height = min(
            area.bottom - area.top, max(384, rect.bottom - rect.top - 2 * margin)
        )
        x = rect.right + gap
        if c["dock_side"] == "left" or (
            c["dock_side"] == "auto" and x + width > area.right
        ):
            x = rect.left - gap - width
        x = max(area.left, min(area.right - width, x))
        y = max(area.top, min(area.bottom - height, rect.top + margin))
        if not s.winfo_viewable():
            s.geometry(f"{width}x{height}+0+0")
            s.deiconify()
            s.update_idletasks()
        top = c["always_on_top"] or a["cfg"]["scrcpy_always_on_top"]
        if s.attributes("-topmost") != int(top):
            s.attributes("-topmost", top)
        # Make the outer Tk popup owned by its own scrcpy window. Windows then
        # raises the pair together, including when scrcpy was launched directly.
        bar = ui.GetParent(W.HWND(s.winfo_id()))
        popup = W.HWND(bar)
        if ui.GetWindow(popup, 4) != h.value:  # GW_OWNER
            set_window_long(popup, -8, h.value)  # GWLP_HWNDPARENT
        flags = 0x10 | 0x200  # SWP_NOACTIVATE | SWP_NOOWNERZORDER
        if ui.GetForegroundWindow() not in (h.value, bar) and not top:
            flags |= 0x4  # SWP_NOZORDER
        ui.SetWindowPos(popup, -1 if top else 0, x, y, width, height, flags)

    def track(self):
        try:
            for d, a in list(self.sessions.items()):
                rc = a["proc"].poll()
                if rc is not None:
                    if a["rail"]:
                        a["rail"].destroy()
                    self.sessions.pop(d)
                    if self.running == d or d in self.group:
                        self.stop.set()
                    if self.device.get() == d:
                        self.still_view()
                    self.log(
                        d
                        + " 投屏已结束"
                        + (
                            "  " + a["log"].read_text("utf8", errors="replace")[-260:]
                            if rc
                            else ""
                        )
                    )
                    continue
                if not a["hwnd"]:
                    handle = ui.FindWindowW(None, a["title"])
                    pid = W.DWORD()
                    if handle:
                        ui.GetWindowThreadProcessId(W.HWND(handle), ctypes.byref(pid))
                    if not handle or pid.value != a["proc"].pid:
                        if time.monotonic() - a["start"] > 30:
                            self.log("未找到投屏窗口，请检查设备和启动参数")
                            self.end_mirror(d)
                        continue
                    a["hwnd"] = handle
                    a["original_client"] = client_size(W.HWND(handle))
                    if (
                        self.device.get() == d
                        and a["cfg"]["embedded"]
                        and not a["full"]
                    ):
                        self.embed(d, True)
                sync_video_size(a)
                if a["inside"]:
                    if d != self.device.get():
                        self.embed(d, False)
                    elif self.active_view:
                        self.resize_live(a)
                else:
                    self.floating(d, a)
            a = self.sessions.get(self.device.get())
            if bool(self.rail.winfo_manager()) == bool(
                a and a["hwnd"] and not a["inside"]
            ):
                self.layout_rail()
            self.refresh_status()
        finally:
            self.after(max(40, self.config_live["track_interval_ms"]), self.track)


FIELDS = {
    "点击": ["X", "Y"],
    "滑动": ["X", "Y", "终点X", "终点Y", "时长ms"],
    "等待": ["时长ms"],
    "找图点击": ["图片", "阈值", "超时ms", "未找到"],
    "判断图片": ["图片", "阈值", "超时ms", "未找到"],
    "按键": ["键名"],
    "跳转": ["目标"],
    "结束": [],
}
DEFAULT = dict(
    zip(
        [
            "X",
            "Y",
            "终点X",
            "终点Y",
            "时长ms",
            "图片",
            "阈值",
            "超时ms",
            "未找到",
            "键名",
            "目标",
        ],
        ["540", "1200", "540", "500", "500", "", "0.90", "1500", "下一步", "BACK", "1"],
    )
)
KEYS = [
    "BACK",
    "HOME",
    "ENTER",
    "APP_SWITCH",
    "DPAD_UP",
    "DPAD_DOWN",
    "DPAD_LEFT",
    "DPAD_RIGHT",
    "SPACE",
    "WAKEUP",
    "SLEEP",
]


def encode(im):
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def decode(data):
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def check(rows, size, loops):
    w, h = size

    def assert_range(x, a, b):
        return a <= int(x) <= b

    if not (1 <= w <= 16000 and 1 <= h <= 16000 and 0 <= loops <= 99999):
        raise ValueError("尺寸或轮数无效")
    for n, r in enumerate(rows, 1):
        for f in FIELDS[r["动作"]]:
            v = r[f]
            try:
                if f.endswith(("X", "Y")):
                    ok = assert_range(v, 0, (w if f.endswith("X") else h) - 1)
                elif f.endswith("ms"):
                    ok = assert_range(v, 0, 3600000)
                elif f == "图片":
                    im = decode(v)
                    ok = (
                        im.width <= w
                        and im.height <= h
                        and min(im.size) >= 5
                        and np.std(np.asarray(im.convert("L"))) > 1
                    )
                elif f == "阈值":
                    ok = 0.1 <= float(v) <= 1
                elif f == "键名":
                    ok = v in KEYS
                else:
                    ok = (f == "未找到" and v in ("下一步", "结束")) or assert_range(
                        v, 1, len(rows)
                    )
            except Exception:
                ok = False
            if not ok:
                raise ValueError(
                    f"第 {n} 步的「{f}」无效，请检查范围或重新框选有细节的图片"
                )


def match(frame, template):
    a, b = [np.asarray(i.convert("L")) for i in (frame, template)]
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED))
    return score, x + template.width // 2, y + template.height // 2


def execute(rows, size, loops, capture, send, log, stop, dry=False, pause=None):
    def ready():
        while pause is not None and pause.is_set():
            if stop.wait(0.05):
                return False
        return not stop.is_set()

    check(rows, size, loops)
    w, h = size

    def grab():
        im = capture()
        if abs(im.width * h / (im.height * w) - 1) > 0.06:
            raise ValueError("屏幕比例不符，请检查横竖屏或新建脚本")
        return im

    actual = None
    count = turn = 0
    while rows and (loops == 0 or turn < loops):
        turn += 1
        i = 0
        while i < len(rows):
            if not ready():
                return
            count += 1
            if dry and count > 100:
                return log("试跑达到 100 步上限")
            r = rows[i]
            op = r["动作"]
            i += 1
            log(f"第 {turn} 轮   ·   {i}  {op}")

            def point(x, y):
                nonlocal actual
                if actual is None:
                    actual = grab().size
                return [int(x) * actual[0] // w, int(y) * actual[1] // h]

            cmd = None
            if op == "结束":
                return
            if op == "点击":
                cmd = ["tap", *point(r["X"], r["Y"])]
            if op == "滑动":
                cmd = [
                    "swipe",
                    *point(r["X"], r["Y"]),
                    *point(r["终点X"], r["终点Y"]),
                    int(r["时长ms"]),
                ]
            if op == "按键":
                cmd = ["keyevent", r["键名"]]
            if op == "跳转":
                i = int(r["目标"]) - 1
            if op == "等待" and not dry:
                remaining = int(r["时长ms"]) / 1000
                while remaining > 0 and ready():
                    part = min(0.05, remaining)
                    stop.wait(part)
                    remaining -= part
            if op in ("判断图片", "找图点击"):
                template = decode(r["图片"])
                end = time.monotonic() + int(r["超时ms"]) / 1000
                while ready():
                    im = grab()
                    if actual is None:
                        actual = im.size
                    if im.size != actual:
                        raise ValueError("屏幕尺寸已变化")
                    score, x, y = match(im.resize(size), template)
                    if score >= float(r["阈值"]):
                        log(f"命中 {score:.3f}  ({x}, {y})")
                        if op == "找图点击":
                            cmd = ["tap", *point(x, y)]
                        break
                    if dry or time.monotonic() >= end:
                        dest = r["未找到"]
                        log(f"未命中 {score:.3f} → {dest}")
                        if dest == "结束":
                            return
                        if dest != "下一步":
                            i = int(dest) - 1
                        break
                    stop.wait(0.25)
            if cmd and ready():
                log("  ".join(map(str, cmd)))
                if not dry:
                    send(*cmd)
            if stop.wait(0.025 if dry else 0.12):
                return


def adb(folder, *args):
    p = subprocess.run(
        [str(folder / "adb.exe"), *map(str, args)],
        capture_output=True,
        timeout=15,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    if p.returncode:
        raise RuntimeError(p.stderr.decode(errors="replace")[-300:])
    return p.stdout


class Studio(Workspace, Projection, tk.Tk):
    def __init__(self):
        super().__init__()
        self.settings_path = CONFIG
        self.language = "zh"
        self.folder = TOOLS
        self.events = queue.Queue()
        self.busy = False
        self.stop = threading.Event()
        self.paused = threading.Event()
        self.running = None
        self.group = set()
        self.init_projection()
        self.path = None
        self.dirty = False
        self.rows = []
        self.im = None
        self.size = (1080, 2340)
        self.data = ""
        self.start = None

        self.build_workspace(FIELDS, DEFAULT, KEYS)
        self.after(120, self.track)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(60, self.poll)

    def report_callback_exception(self, kind, value, tb):
        mb.showerror(self.tr("操作未完成"), self.tr(value))

    def poll(self):
        if self.busy and ctypes.windll.user32.GetAsyncKeyState(119) & 0x8000:
            self.stop.set()
        while not self.events.empty():
            fn = self.events.get()
            try:
                fn()
            except Exception as e:
                self.log(e)
        self.after(60, self.poll)

    def job(self, fn, done):
        if self.busy:
            return self.log("任务进行中，请先停止")
        self.busy = True
        self.stop.clear()

        def worker():
            try:
                result = fn()
                self.events.put(lambda: done(result))
            except Exception as e:
                self.events.put(lambda s=str(e): self.log("出错  " + s))
            finally:
                self.events.put(self.finished)

        threading.Thread(target=worker, daemon=True).start()

    def finished(self):
        self.busy = False
        self.running = None
        self.group.clear()
        self.paused.clear()
        self.update_pause()

    def toggle_pause(self):
        if not self.running:
            return self.log("当前没有运行中的自定义脚本")
        if self.paused.is_set():
            self.paused.clear()
            self.update_pause()
            self.log("继续执行")
        else:
            self.paused.set()
            self.update_pause()
            self.log("已请求暂停，当前设备指令完成后生效")

    def tools(self):
        p = fd.askdirectory(title=self.tr("选择含 adb.exe 和 scrcpy.exe 的目录"))
        if p:
            if self.sessions or self.busy:
                return self.log("请先停止投屏与脚本")
            if not has_tools(Path(p)):
                raise ValueError(self.tr("选择含 adb.exe 和 scrcpy.exe 的目录"))
            self.folder = Path(p)
            self.tool_label.configure(text=str(self.folder))
            self.refresh()

    def refresh(self):
        def done(raw):
            ids = [
                s.split()[0]
                for s in raw.decode().splitlines()
                if s.endswith("\tdevice")
            ]
            self.device["values"] = ids
            self.device.set(old if old in ids else ids[0] if len(ids) == 1 else "")
            self.devices.delete(0, "end")
            for name in ids:
                self.devices.insert("end", name)
            self.switch()
            self.log(
                "请选择设备" if ids else "未发现已授权设备，请检查 USB 调试和手机授权"
            )

        if not self.busy:
            old = self.device.get()
            self.job(lambda: adb(self.folder, "devices"), done)

    def target(self):
        if not self.device.get():
            raise ValueError("请刷新并选择设备")
        return self.folder, self.device.get()

    def grabber(self):
        folder, serial = self.target()
        return lambda: Image.open(
            io.BytesIO(adb(folder, "-s", serial, "exec-out", "screencap", "-p"))
        ).convert("RGB")

    def capture(self):
        serial = self.target()[1]
        grab = self.grabber()

        def done(im):
            if serial != self.device.get():
                return
            self.save_shot(im)
            self.show(im, "设备截图")

        self.background(grab, done)

    def local(self):
        p = fd.askopenfilename(filetypes=[(self.tr("图片"), "*.png *.jpg *.jpeg")])
        if p:
            self.show(Image.open(p).convert("RGB"), "本地截图")

    def show(self, im, title):
        if not self.rows:
            self.size = im.size
        if abs(im.width * self.size[1] / (im.height * self.size[0]) - 1) > 0.06:
            raise ValueError("比例不一致，请先新建脚本")
        self.im = im.resize(self.size)
        self.still_view()
        self.book.select(0)
        self.draw()

    def draw(self, *args):
        c = self.cv
        c.delete("all")
        if self.im is None:
            return
        w, h = c.winfo_width(), c.winfo_height()
        a, b = self.im.size
        self.scale = min(w / a, h / b)
        self.dx, self.dy = (w - a * self.scale) / 2, (h - b * self.scale) / 2
        self.photo = ImageTk.PhotoImage(
            self.im.resize((max(1, int(a * self.scale)), max(1, int(b * self.scale))))
        )
        c.delete("all")
        c.create_image(self.dx, self.dy, image=self.photo, anchor="nw")

    def press(self, e):
        if self.im is None:
            return
        if (
            self.dx <= e.x < self.dx + self.im.width * self.scale
            and self.dy <= e.y < self.dy + self.im.height * self.scale
        ):
            self.start = (e.x, e.y)

    def drag(self, e):
        if self.start:
            self.cv.delete("pick")
            self.cv.create_rectangle(
                *self.start, e.x, e.y, outline="#11bfa1", width=2, tags="pick"
            )

    def release(self, e):
        if not self.start:
            return

        def pos(x, y):
            return max(0, min(self.im.width - 1, int((x - self.dx) / self.scale))), max(
                0, min(self.im.height - 1, int((y - self.dy) / self.scale))
            )

        x, y = pos(*self.start)
        self.start = None
        u, v = pos(e.x, e.y)
        self.cv.delete("pick")
        if self.op.get() in ("找图点击", "判断图片"):
            if min(abs(x - u), abs(y - v)) < 5:
                return self.log("请拖动框选图片区域")
            self.setpic(
                self.im.crop((min(x, u), min(y, v), max(x, u) + 1, max(y, v) + 1))
            )
            self.cv.create_rectangle(
                *(
                    t * self.scale + off
                    for t, off in [
                        (x, self.dx),
                        (y, self.dy),
                        (u, self.dx),
                        (v, self.dy),
                    ]
                ),
                outline="#11bfa1",
                tags="pick",
            )
        else:
            if self.op.get() != "滑动":
                self.op.set("点击")
            for k, t in zip(["X", "Y", "终点X", "终点Y"], [x, y, u, v]):
                self.vars[k].set(t)
            a, b = self.dx + x * self.scale, self.dy + y * self.scale
            self.cv.create_oval(
                a - 5, b - 5, a + 5, b + 5, outline="#11bfa1", width=2, tags="pick"
            )
            if self.op.get() == "滑动":
                self.cv.create_line(
                    a, b, e.x, e.y, arrow="last", fill="#11bfa1", width=2, tags="pick"
                )
            self.form()

    def template(self):
        p = fd.askopenfilename(
            initialdir=HOME, filetypes=[(self.tr("图片"), "*.png *.jpg *.jpeg")]
        )
        if p:
            self.setpic(Image.open(p).convert("RGB"))

    def setpic(self, im):
        self.data = encode(im)
        if self.op.get() != "判断图片":
            self.op.set("找图点击")
        self.form()

    def test(self):
        if self.im is None:
            return self.log("请先打开截图或获取设备截图")
        if not self.data:
            return self.log("先载入模板或框选图片")
        im = decode(self.data)
        if im.width > self.im.width or im.height > self.im.height:
            raise ValueError("模板超过截图大小")
        s, x, y = match(self.im, im)
        self.log(f"最佳匹配 {s:.3f}   中心 ({x}, {y})")
        a, b = self.dx + x * self.scale, self.dy + y * self.scale
        w, h = im.width * self.scale / 2, im.height * self.scale / 2
        self.cv.delete("pick")
        self.cv.create_rectangle(
            a - w, b - h, a + w, b + h, outline="#ffbc55", width=2, tags="pick"
        )

    def index(self):
        return int(self.tree.selection()[0]) if self.tree.selection() else None

    def select(self, *args):
        i = self.index()
        if i is None:
            return
        r = self.rows[i]
        self.op.set(r["动作"])
        for k in FIELDS[r["动作"]]:
            if k == "图片":
                self.data = r[k]
            else:
                self.vars[k].set(r[k])
        self.form()

    def move(self, d):
        i = self.index()
        if i is not None and 0 <= i + d < len(self.rows):
            self.rows.insert(i + d, self.rows.pop(i))
            self.dirty = True
            self.render(i + d)

    def edit(self, mode):
        i = self.index()
        if mode != "add" and i is None:
            return
        if mode == "del":
            self.rows.pop(i)
        elif mode == "copy":
            self.rows.insert(i + 1, self.rows[i].copy())
            i += 1
        else:
            op = self.op.get()
            r = {
                "动作": op,
                **{
                    k: self.data if k == "图片" else self.vars[k].get()
                    for k in FIELDS[op]
                },
            }
            if mode == "add":
                i = len(self.rows)
                self.rows.append(r)
            else:
                self.rows[i] = r
        self.dirty = True
        self.render(i)

    def confirm(self):
        return not self.dirty or mb.askyesno(
            self.tr("尚未保存"), self.tr("放弃未保存的修改？")
        )

    def new(self):
        if self.confirm():
            self.rows, self.path, self.dirty = [], None, False
            self.size = self.im.size if self.im else (1080, 2340)
            self.loops.delete(0, "end")
            self.loops.insert(0, "1")
            self.render()

    def save(self, other=False):
        loops = int(self.loops.get())
        check(self.rows, self.size, loops)
        p = (
            self.path
            if self.path and not other
            else fd.asksaveasfilename(
                defaultextension=".json", filetypes=[(self.tr("镜流脚本"), "*.json")]
            )
        )
        if p:
            path = Path(p)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(
                    dict(size=self.size, loops=loops, steps=self.rows),
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf8",
            )
            tmp.replace(path)
            self.path, self.dirty = path, False
            self.render(self.index())
            self.log("已保存 " + str(path))

    def load(self):
        if not self.confirm():
            return
        p = fd.askopenfilename(
            initialdir=HOME, filetypes=[(self.tr("镜流脚本"), "*.json")]
        )
        if not p:
            return
        doc = json.loads(Path(p).read_text(encoding="utf-8-sig"))
        size = tuple(doc["size"])
        check(doc["steps"], size, doc["loops"])
        self.rows, self.size, self.path, self.dirty = doc["steps"], size, Path(p), False
        self.loops.delete(0, "end")
        self.loops.insert(0, str(doc["loops"]))
        if self.im is not None and self.im.size != size:
            self.im = None
            self.start = None
            self.update_caption()
            self.draw()
        self.render(0)

    def run(self, dry):
        if dry and self.im is None:
            return self.log("离线试跑需要先打开截图或获取设备截图")
        if not self.rows or self.busy:
            return self.log("请先添加步骤或等待当前任务完成")
        rows, size, loops, im = (
            self.rows.copy(),
            self.size,
            int(self.loops.get()),
            self.im,
        )
        check(rows, size, loops)
        if dry:
            capture, send = lambda: im, None
        else:
            folder, serial = self.target()
            capture = self.grabber()

            def send(*cmd):
                return adb(folder, "-s", serial, "shell", "input", *cmd)

            if not self.confirm_live_run(
                self.tr(
                    "将在 {device} 上执行 {steps} 步，轮数 {loops}。\n请核对当前界面和跳转，按 F8 停止。"
                ).format(
                    device=serial, steps=len(rows), loops=loops or self.tr("无限")
                ),
            ):
                return
        self.log("离线试跑" if dry else "运行已提交的步骤，编辑仅对下次生效")

        def report(s):
            self.events.put(lambda: self.log(s))

        if not dry and self.vars_cfg["bot_observe_only"].get():
            self.log("仅识别模式，跳过全部触控和按键")

            def send(*args):
                return None

        self.running = "offline" if dry else serial
        self.job(
            lambda: execute(
                rows, size, loops, capture, send, report, self.stop, dry, self.paused
            ),
            lambda _: self.log("已停止" if self.stop.is_set() else "执行结束"),
        )

    def close(self):
        if self.confirm():
            self.stop.set()
            for serial in list(self.sessions):
                if self.config_live["close_scrcpy_on_exit"]:
                    self.end_mirror(serial)
                else:
                    self.embed(serial, False)
            self.destroy()


if __name__ == "__main__":
    Studio().mainloop()
