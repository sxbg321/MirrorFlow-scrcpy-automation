"""Package only the tested executable, user guides and license notices."""
import hashlib
import subprocess
import sys
from importlib import metadata
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import cv2

import bundled_tools as tools
from release import app_version, archive_name

FILES = Path("packaging-files")


def template(name, tag):
    return (FILES / name).read_text(encoding="utf8").replace(
        "@APP@", tag[1:]
    ).replace("@SCRCPY@", tools.VERSION).replace("@SHA256@", tools.SHA256)


def licenses():
    for pkg in ["numpy", "Pillow", "PyInstaller"]:
        for item in metadata.files(pkg):
            if ".dist-info/" in str(item) and item.name.lower() in ("license", "license.txt", "copying.txt"):
                yield pkg + ".txt", item.locate()
                break
        else:
            raise FileNotFoundError(pkg + " license")
    for name in ("LICENSE.txt", "LICENSE-3RD-PARTY.txt"):
        yield "OpenCV-" + name, Path(cv2.__file__).parent / name
    base = Path(sys.base_prefix)
    yield "Python.txt", base / "LICENSE.txt"
    yield "Tk.txt", base / "tcl/tk8.6/license.terms"
    for name in ("Tcl", "SDL", "libusb", "FFmpeg"):
        yield name + ".txt", FILES / (name + ".txt")


def package(tag):
    app_version(tag)
    folder = Path("build") / tools.FOLDER
    archive = Path("build") / tools.ARCHIVE
    tools.verify_archive(archive)
    with ZipFile(archive) as source:
        license_text = source.read(f"{folder.name}/LICENSE.txt")
    path = Path("packages") / archive_name(tag, tools.VERSION)
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as out:
        out.write("dist/MirrorFlow.exe", "MirrorFlow/MirrorFlow.exe", ZIP_STORED)
        out.write("LICENSE", "MirrorFlow/LICENSE.txt")
        for name in ("START-HERE.txt", "使用说明.txt"):
            out.writestr("MirrorFlow/" + name, template(name, tag))
        prefix = "MirrorFlow/licenses/"
        out.writestr(prefix + "THIRD-PARTY.txt", template("THIRD-PARTY.txt", tag))
        out.writestr(prefix + "scrcpy.txt", license_text)
        for name, file in licenses():
            out.write(file, prefix + name)
    with ZipFile(path) as out:
        if out.testzip():
            raise ValueError("Corrupt package")
        out.extractall("build/smoke")
    with path.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    path.with_suffix(".zip.sha256").write_bytes(f"{sha}  {path.name}\n".encode("ascii"))
    print(path, sha)


def check_runtime():
    runtime = Path("build/smoke/MirrorFlow/runtime") / tools.FOLDER
    with ZipFile(Path("build") / tools.ARCHIVE) as source:
        for file in source.infolist():
            if not file.is_dir() and (runtime / Path(file.filename).name).read_bytes() != source.read(file):
                raise ValueError(f"Runtime mismatch: {file.filename}")
    for name, arg in (("adb.exe", "version"), ("scrcpy.exe", "--version")):
        subprocess.run([runtime / name, arg], check=True, timeout=15)
    help_text = subprocess.check_output([runtime / "scrcpy.exe", "--help"], timeout=15)
    from studio import BASE, command
    for args in (BASE, dict(BASE, audio=True, scrcpy_window_height=0)):
        for opt in command(runtime, "serial", "window", args)[1:]:
            if opt.startswith("--") and opt.split("=")[0].encode() not in help_text:
                raise ValueError(f"Missing scrcpy option: {opt}")


if __name__ == "__main__":
    if sys.argv[1] == "verify":
        check_runtime()
    else:
        package(sys.argv[1])
