# MirrorFlow · 镜流

Windows 上的 Android 投屏和可视化脚本编辑器。用 [scrcpy](https://github.com/Genymobile/scrcpy) 查看和控制手机，用截图选取坐标或框选图片，再把操作编排成可重复运行的 JSON 脚本。

A Windows desktop companion for scrcpy with a Chinese visual workflow editor, image matching and multi-device controls.

## 从一次截图开始

1. **连接手机**。在已授权的设备上开启 USB 调试，连接电脑后点「刷新设备」。无线配对和批量投屏在「设备连接」中。
2. **选择投屏方式**。「内嵌投屏」在左侧显示手机。「独立投屏」打开带跟随侧栏的窗口，最小化工作台后仍可使用。侧栏的太阳图标控制实体屏幕，相机图标保存截图。
3. **编排操作**。点「设备截图」或「打开截图」，单击画面取点，选择「滑动」后拖动选取起止位置，或选择「找图点击」后框选按钮。点「追加步骤」写入列表，修改已有步骤后点「更新选中行」。
4. **先验证，再运行**。「离线试跑」使用静态截图，跳过等待和重试，最多执行 100 步，不发送设备指令。确认设备和画面后再点「运行」。按 **F8** 停止，已经发出的操作无法撤回。

## Windows 环境

建议使用 64 位 Windows 10/11、Python 3.12（含 Tkinter）和 scrcpy 4.0。程序使用 Win32 窗口接口，暂不支持 macOS 和 Linux。

下载并解压 [scrcpy 官方 Windows 发行包](https://github.com/Genymobile/scrcpy/releases)，保留其中的 DLL 和服务端文件。将整个目录放在项目下并命名为 `scrcpy`，或启动后在「侧栏与脚本」选择同时含有 `adb.exe` 和 `scrcpy.exe` 的目录，保存设置。

在项目目录中打开 PowerShell，执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe studio.py
```

## 脚本示例

无需连接手机即可试用。打开 [example.json](example.json)，再打开一张 1080 × 2400 的本地截图，点「离线试跑」。日志应依次显示第 1、2、4 步。示例只包含等待、跳转和结束。

| 动作 | 行为 |
| --- | --- |
| 点击、滑动、按键 | 按基准画面缩放坐标，滑动时长用毫秒表示 |
| 找图点击 | 在截图中匹配模板，命中后点击中心 |
| 判断图片 | 命中后执行下一步，超时后可跳到指定行、继续或结束 |
| 等待、跳转、结束 | 控制执行顺序。跳转使用绝对行号，调整排序后请核对 |

轮数为 0 表示无限循环。向前跳转也可能形成循环。离线试跑无法模拟操作后的页面变化。可先勾选「仅识别」观察实时匹配结果，再用单台设备运行一轮。批量任务共用暂停和停止控制。

## 常见问题

- **启动后左侧空白**。这是初始状态。启动投屏，或手动打开截图。
- **独立投屏有黑边**。选择侧栏的「… → 适配画面比例」。初始宽高为上限，程序会按画面比例缩放。
- **无法匹配图片**。用当前设备重新截图，选择有明显细节的区域。先用「测试识图」查看分数，再调整阈值。横竖屏和界面布局变化会影响结果。

## 测试与构建

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name MirrorFlow studio.py
```

输出为 `dist\MirrorFlow.exe`。构建产物仍需单独配置 scrcpy 和 ADB。单元测试使用合成图片和模拟操作，不需要手机。

## 隐私与许可

仅在有权控制的设备上使用。配置文件可能包含无线调试地址，日志可能包含设备序列号，脚本会内嵌所选区域的图片。提交问题或分享脚本前请检查内容。仓库默认忽略本地配置、日志、截图目录和用户保存的 JSON 脚本。

MirrorFlow 使用 [MIT 许可证](LICENSE)。本项目独立于 scrcpy，未打包 scrcpy、ADB、游戏素材或第三方二进制文件。各依赖沿用各自的许可证。
