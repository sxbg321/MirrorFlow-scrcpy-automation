"""Offline installation of the pinned Windows scrcpy distribution."""

import hashlib
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

VERSION = "5.2"
FOLDER = f"scrcpy-win64-v{VERSION}"
ARCHIVE = FOLDER + ".zip"
URL = f"https://github.com/Genymobile/scrcpy/releases/download/v{VERSION}/{ARCHIVE}"
SHA256 = "f5f70ed1f7fa09577f1b6d79743623bfd52f325c5e4d3c37eec6771d8234e0fa"


def verify_archive(path):
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
            raise ValueError("scrcpy archive failed SHA-256 verification")


def has_tools(folder):
    return all((folder / name).is_file() for name in ("adb.exe", "scrcpy.exe"))


def install(archive, home):
    # ADB may outlive MirrorFlow. Do not run it from PyInstaller's transient folder.
    verify_archive(archive)
    target = home / "runtime" / FOLDER
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as package:
        for item in package.infolist():
            if item.is_dir():
                continue
            name = Path(item.filename).name
            if item.filename != f"{FOLDER}/{name}":
                raise ValueError("Unexpected file in scrcpy archive")
            dest = target / name
            if dest.is_file() and dest.stat().st_size == item.file_size:
                with dest.open("rb") as current:
                    if _crc(current) == item.CRC:
                        continue
            with tempfile.NamedTemporaryFile(dir=target, delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                with package.open(item) as source, tmp_path.open("wb") as output:
                    shutil.copyfileobj(source, output)
                os.replace(tmp_path, dest)
            finally:
                tmp_path.unlink(missing_ok=True)
    if not has_tools(target) or not (target / "scrcpy-server").is_file():
        raise ValueError("Incomplete scrcpy installation")
    return target


def _crc(stream):
    import zlib

    value = 0
    while chunk := stream.read(1024 * 1024):
        value = zlib.crc32(chunk, value)
    return value


def discover(home):
    if getattr(sys, "frozen", False):
        archive = Path(sys._MEIPASS) / ARCHIVE
        if archive.is_file():
            return install(archive, home)
    choices = (home / "scrcpy", home / FOLDER, home / "runtime" / FOLDER, home)
    return next((p for p in choices if has_tools(p)), home)


def selected_folder(home, default, config):
    # Legacy settings always stored an absolute path, even for default tools.
    # Only honor an explicit override when running the self-contained edition.
    if default == home / "runtime" / FOLDER and config.get("custom_tools") is not True:
        return default
    value = config.get("folder")
    if not value:
        return default
    folder = home / value
    return folder if has_tools(folder) else default


def portable_path(home, folder):
    return str(folder.relative_to(home)) if folder.is_relative_to(home) else str(folder)
