# MirrorFlow | Android screen mirroring and visual automation for Windows

[简体中文](README.md) · **English**　|　[Setup](#setup) · [Offline tutorial](#offline-tutorial) · [Screenshots](#screenshots) · [Troubleshooting](#troubleshooting)

**Mirror an Android phone on your PC, select a button on a screenshot, and let MirrorFlow find and tap it.** MirrorFlow combines [scrcpy](https://github.com/Genymobile/scrcpy), ADB and OpenCV in a visual editor. You can control a single device or run the same sequence on several phones.

![MirrorFlow editor with the Start session button selected and a seven-step script](docs/editor.png)

*The app interface is in Simplified Chinese. This guide pairs English instructions with the labels you see on screen. The screenshots use a fictional phone screen and demo device names.*

| Goal | Where to start |
| --- | --- |
| Mirror a phone over USB or Wi-Fi | Choose **内嵌投屏** for an embedded view or **独立投屏** for a separate window. |
| Control the phone from Windows | Use the mirror or the sidebar for navigation, volume, screen power and screenshots. |
| Automate taps, swipes and long presses | Pick coordinates on a screenshot and set a duration or repeat count. |
| Act only when a button appears | Select a template, set a match threshold and choose what happens on timeout. |
| Run a script on multiple phones | Open **设备连接** (Devices), select the targets and choose **批量运行当前脚本** (Run current script on selected devices). |

## Setup

Use 64-bit Windows 10 or 11 and Python 3.12 with Tkinter. The desktop controls use Win32 APIs. There is no macOS or Linux build.

1. Download and extract this repository or clone it with Git. Open PowerShell in the folder that contains `studio.py`.
2. To mirror a phone, extract the [official scrcpy Windows package](https://github.com/Genymobile/scrcpy/releases) into a folder named `scrcpy` next to `studio.py`. Keep the DLLs and server files together. MirrorFlow was developed with scrcpy 4.0. You can skip this step for the offline tutorial.
3. Install the Python dependencies and launch the editor.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe studio.py
```

If you already have scrcpy, open **侧栏与脚本** (Sidebar & scripts) → **更换工具目录** (Change tools folder). Select the folder containing both `scrcpy.exe` and `adb.exe`, then click **保存设置** (Save settings).

## Offline tutorial

You can reproduce the first screenshot without connecting a phone.

1. Click **打开** (Open) and select [docs/focus-session.json](docs/focus-session.json). Click **打开截图** (Open screenshot) and select [docs/demo.png](docs/demo.png).
2. Select step 4, **判断图片** (Check for image), and click **测试识图** (Test match). An orange outline should surround **Start session**. The log should report a center near `(180, 695)`.
3. Click **离线试跑** (Dry run). The match takes you to step 5, which logs a simulated tap. Try another 360 × 800 screenshot without the button. Step 4 should jump to step 7 and end the script.

**Use Dry run for the demo.** It reads one static image, skips delays and retries, and stops after 100 steps. **运行** (Run) sends real gestures to the selected device.

## Connect a phone

Enable USB debugging on a device you are authorized to control, connect the cable and approve the computer on the phone. Click **刷新设备** (Refresh devices) and select the device at the top. For wireless debugging, open **设备连接** (Devices) and use the pairing port and code to pair, then the connection port to connect.

Click **设备截图** (Capture screen) to freeze a frame for editing. **实时投屏** (Live view) returns to the mirror. Use **追加步骤** (Append step) for a new action or **更新选中行** (Update selected row) to keep edits to an existing one.

Before a live run, verify the target and start with one loop. Press **F8** to stop. An action already sent to the phone cannot be undone.

## Screenshots

### Draw a swipe

Select **滑动** (Swipe) and drag from the start point to the end point. The arrow below shows an upward swipe from `(300, 575)` to `(300, 205)` over 380 ms.

![Swipe direction, start and end coordinates, and gesture duration](docs/swipe.png)

### Branch on an image match

**判断图片** (Check for image) checks the screen without tapping. **找图点击** (Find and tap) taps the center of the match. In this example, step 4 waits up to three seconds for a score of at least 0.90 during a live run. If the button never appears, it jumps to step 7.

![Template preview, match threshold, timeout, fallback step and match score](docs/matching.png)

### Keep the controls beside the mirror

<table>
<tr>
<td width="34%"><img src="docs/floating.png" alt="Floating sidebar beside the demo screen" width="280"></td>
<td valign="top">

**独立投屏** (Separate window) stays available when the editor is minimized. Hover over an icon for its tooltip. The sun toggles the physical display, and the camera saves a screenshot. The bottom **…** menu brings back the editor or docks the mirror.

**侧栏与脚本** (Sidebar & scripts) controls docking, screenshot storage and the tools folder. Enable **仅识别** (Observe only) to check live matches without sending scripted touches or key events. Manual controls remain active.

<img src="docs/sidebar-settings.png" alt="Docking, screenshot storage and observe-only mode">
</td>
</tr>
</table>

### Tune the stream and choose devices

| 投屏设置 · Mirroring | 设备连接 · Devices |
| --- | --- |
| ![Video codec, frame rate, audio and window options](docs/display.png) | ![Wireless pairing and multi-device selection](docs/devices.png) |
| Save the video, audio or window settings and restart the mirror to apply them. | The list controls batch operations. The device selector at the top controls single-device scripts and screenshots. |

## Script reference

Scripts are JSON files. The [minimal example](example.json) uses only waits, a jump and an end step. Open it with the [demo image](docs/demo.png) and run it offline to see steps 1, 2 and 4 in the log.

| Label | Behavior |
| --- | --- |
| 点击 · Tap | Tap a point. Coordinates scale from the script's reference size to the device. |
| 滑动 · Swipe | Drag between points. For a long press, set both points to the same coordinates and increase the duration. |
| 按键 · Key | Send an Android key event such as Back or Home. |
| 等待 · Wait | Pause for the given number of milliseconds. |
| 判断图片 · Check for image | Continue on a match. On timeout, continue, jump to another row or end. |
| 找图点击 · Find and tap | Match a template and tap its center. |
| 跳转 · Jump | Go to an absolute row number. Recheck targets after reordering steps. |
| 结束 · End | Stop the script, including any remaining loops. |

A loop count of zero repeats indefinitely. A backward jump can also loop forever. Pause and stop apply to the whole batch when running on multiple devices.

## Troubleshooting

- **Blank left pane.** This is intentional at startup. Open a local screenshot or start mirroring.
- **Black bars around the separate window.** Choose **… → 适配画面比例** (Fit aspect ratio). The initial width and height are upper bounds.
- **Image not found.** Capture a fresh frame in the same orientation. Select a distinctive region, test it on screens where it is present and absent, then adjust the threshold.
- **Script edits are missing.** Click **更新选中行** (Update selected row) before saving the script.

## Tests and Windows build

Run these commands from the project folder after setup.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name MirrorFlow studio.py
```

The tests use synthetic images and simulated input. The executable in `dist\MirrorFlow.exe` still needs a separate copy of scrcpy and ADB for device control.

## Privacy and license

Settings may contain wireless debugging addresses, logs may contain device identifiers, and scripts embed image templates. Review them before sharing. The repository ignores local settings, logs, the default screenshot folder and user scripts by default.

MirrorFlow is an independent project released under the [MIT License](LICENSE). This repository does not bundle scrcpy, ADB or third-party binaries. Dependencies retain their own licenses.
