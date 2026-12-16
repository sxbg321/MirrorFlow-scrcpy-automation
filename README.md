# MirrorFlow | Android screen mirroring and visual automation for Windows

**English** · [简体中文](README.zh-CN.md)　|　[Setup](#setup) · [Offline tutorial](#offline-tutorial) · [Screenshots](#screenshots) · [Troubleshooting](#troubleshooting)

**Mirror an Android phone on Windows and build automation scripts without writing code.** Select a button in a screenshot and MirrorFlow can find and tap it on the phone. MirrorFlow combines [scrcpy](https://github.com/Genymobile/scrcpy), ADB and OpenCV in a visual editor. You can control a single device or run the same sequence on several phones.

**[Download the Windows x64 portable ZIP](https://github.com/sxbg321/MirrorFlow-scrcpy-automation/releases/latest)** · Choose the MirrorFlow ZIP under **Assets**, extract it to a writable folder and start `MirrorFlow.exe`. The executable includes scrcpy 5.1 and ADB. No Python installation, PATH changes or first-run download are needed.

**Interface language** · Click **EN** in the upper right to switch from the default Chinese interface to English. Click **中文** to switch back. MirrorFlow remembers your choice. Both languages use the same script files. Click **Activity** to collapse or expand the log.

![MirrorFlow editor with the Start session button selected and a seven-step script](docs/en/editor.png)

*The screenshots use a fictional phone screen and demo device names. The canvas starts blank.*

| Goal | Where to start |
| --- | --- |
| Mirror a phone over USB or Wi-Fi | Choose **Embed** to dock the phone in the editor or **Separate window** to keep it alongside other apps. |
| Control the phone from Windows | Use the mirror or the sidebar for navigation, volume, screen power and screenshots. |
| Automate taps, swipes and long presses | Pick coordinates on a screenshot and set a duration or repeat count. |
| Act only when a button appears | Select a template, set a match threshold and choose what happens on timeout. |
| Run a script on multiple phones | Open **Devices**, select the targets and choose **Run on selected**. |

## Setup

### Portable release

Use 64-bit Windows 10 or 11. The first launch unpacks the bundled tools into `runtime/scrcpy-win64-v5.1` beside the executable. Keep that folder writable. To upgrade, replace the executable and keep your local scripts and `MirrorFlow.json`. GitHub's automatic source archives contain only the source files.

### Run from source

Use Python 3.12 with Tkinter. The desktop controls use Win32 APIs. There is no macOS or Linux build.

1. Download and extract this repository or clone it with Git. Open PowerShell in the folder that contains `studio.py`.
2. To mirror a phone, extract the [official scrcpy Windows package](https://github.com/Genymobile/scrcpy/releases) into a folder named `scrcpy` next to `studio.py`. Keep the DLLs and server files together. The portable build uses scrcpy 5.1. You can skip this step for the offline tutorial.
3. Install the Python dependencies and launch the editor.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe studio.py
```

If you already have scrcpy, open **Sidebar & scripts** → **Change tools folder**. Select the folder containing both `scrcpy.exe` and `adb.exe`, then click **Save settings**.

## Offline tutorial

You can reproduce the first screenshot without connecting a phone.

1. Click **Open** and select [docs/focus-session.json](docs/focus-session.json). Click **Open screenshot** and select [docs/demo.png](docs/demo.png).
2. Select step 4, **Check for image**, and click **Test match**. An orange outline should surround **Start session**. The log should report a center near `(180, 695)`.
3. Click **Dry run**. The match takes you to step 5, which logs a simulated tap. Try another 360 × 800 screenshot without the button. Step 4 should jump to step 7 and end the script.

**Use Dry run for the demo.** It reads one static image, skips delays and retries, and stops after 100 steps. **Run** sends real gestures to the selected device.

## Connect a phone

Enable USB debugging on a device you are authorized to control, connect the cable and approve the computer on the phone. Click **Refresh** and select the device at the top. For wireless debugging, open **Devices** and use the pairing port and code to pair, then the connection port to connect.

Click **Capture** to freeze a frame for editing. **Live view** returns to the mirror. Use **Append step** for a new action or **Update step** to keep edits to an existing one.

Before a live run, verify the target and start with one loop. Press **F8** to stop. An action already sent to the phone cannot be undone.

## Screenshots

### Draw a swipe

Select **Swipe** and drag from the start point to the end point. The arrow below shows an upward swipe from `(300, 575)` to `(300, 205)` over 380 ms.

![Swipe direction, start and end coordinates, and gesture duration](docs/en/swipe.png)

### Branch on an image match

**Check for image** checks the screen without tapping. **Find and tap** taps the center of the match. In this example, step 4 waits up to three seconds for a score of at least 0.90 during a live run. If the button never appears, it jumps to step 7.

![Template preview, match threshold, timeout, fallback step and match score](docs/en/matching.png)

### Keep the controls beside the mirror

<table>
<tr>
<td width="34%"><img src="docs/en/floating.png" alt="Floating sidebar beside the demo screen" width="280"></td>
<td valign="top">

In the embedded **Live view**, click a text field on the phone to type with your PC keyboard. Click a field in the script editor to type there again.

**Separate window** keeps the mirror available when the editor is minimized. The sidebar minimizes, restores and comes to the front with the mirror. Hover over an icon for its tooltip. The sun toggles the physical display, and the camera saves a screenshot. The bottom **…** menu brings back the editor or docks the mirror.

**Sidebar & scripts** controls docking, screenshot storage and the tools folder. Enable **Observe only** to check live matches without sending scripted touches or key events. Manual controls remain active.

<img src="docs/en/sidebar-settings.png" alt="Docking, screenshot storage and observe-only mode">
</td>
</tr>
</table>

### Tune the stream and choose devices

| Mirroring | Devices |
| --- | --- |
| ![Video codec, frame rate, audio and window options](docs/en/display.png) | ![Wireless pairing and multi-device selection](docs/en/devices.png) |
| Save the video, audio or window settings and restart the mirror to apply them. | The list controls batch operations. The device selector at the top controls single-device scripts and screenshots. |

## Script reference

Scripts are JSON files. The [minimal example](example.json) uses only waits, a jump and an end step. Open it with the [demo image](docs/demo.png) and run it offline to see steps 1, 2 and 4 in the log.

| Label | Behavior |
| --- | --- |
| Tap | Tap a point. Coordinates scale from the script's reference size to the device. |
| Swipe | Drag between points. For a long press, set both points to the same coordinates and increase the duration. |
| Key | Send an Android key event such as Back or Home. |
| Wake screen / Put screen to sleep | Select either option under **Key** to wake the device or put it to sleep. Waking the screen leaves the lock screen in place. |
| Wait | Pause for the given number of milliseconds. |
| Check for image | Continue on a match. On timeout, continue, jump to another row or end. |
| Find and tap | Match a template and tap its center. |
| Jump | Go to an absolute row number. Recheck targets after reordering steps. |
| End | Stop the script, including any remaining loops. |

A loop count of zero repeats indefinitely. A backward jump can also loop forever. Pause and stop apply to the whole batch when running on multiple devices.

Select **Don't ask again** and click **OK** to skip future single-device run confirmations. To restore the prompt, enable **Confirm single-device runs** in **Sidebar & scripts** and save the settings.

## Troubleshooting

- **Blank left pane.** This is intentional at startup. Open a local screenshot or start mirroring.
- **Black bars around the separate window.** Choose **… → Fit aspect ratio**. The initial width and height are upper bounds.
- **Image not found.** Capture a fresh frame in the same orientation. Select a distinctive region, test it on screens where it is present and absent, then adjust the threshold.
- **Script edits are missing.** Click **Update step** before saving the script.

## Tests and Windows build

Run these commands from the project folder after setup.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe build_portable.py
```

The tests use synthetic images and simulated input. The build downloads the official Windows scrcpy archive, verifies its pinned SHA-256 and embeds it in `dist\MirrorFlow.exe`. To use a local archive, pass `--archive scrcpy-win64-v5.1.zip`.

### Automated releases

[Windows portable · scrcpy](https://github.com/sxbg321/MirrorFlow-scrcpy-automation/actions/workflows/windows.yml) checks the stable Genymobile release daily at 01:23 UTC. It verifies the official Windows x64 archive against the asset SHA-256, runs tests, opens the packaged editor with a clean PATH, and checks the extracted tools. It cannot test mirroring on a real phone.

- **Run workflow → build** builds the current pin and keeps a downloadable artifact for 14 days. It never publishes.
- **Run workflow → check** runs the daily check immediately. A newer version in the same scrcpy major series increments the MirrorFlow patch number and publishes the ZIP and SHA-256 after verification.
- A new scrcpy major version produces a draft. Test both window modes, keyboard input and the sidebar on a phone, then publish the draft as Latest. The next check updates the pin and both READMEs on main.
- Push a new MirrorFlow tag such as `v1.2.3` to release that tagged source with its pinned tools. Use an unused version. Check for pending drafts first.

## Privacy and license

Settings may contain wireless debugging addresses, logs may contain device identifiers, and scripts embed image templates. Review them before sharing. The repository ignores local settings, logs, the default screenshot folder and user scripts by default.

MirrorFlow is an independent project released under the [MIT License](LICENSE). The source tree excludes third-party binaries. The portable release includes the [official scrcpy 5.1 Windows bundle](https://github.com/Genymobile/scrcpy/releases/tag/v5.1), including ADB. See the release's `licenses` folder for third-party notices.
