"""Build the offline Windows executable from a verified official scrcpy ZIP."""

import argparse
import subprocess
import sys
from pathlib import Path
from urllib.request import urlretrieve

from bundled_tools import ARCHIVE, URL, verify_archive

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Local copy of " + ARCHIVE)
    parser.add_argument("--output", type=Path, default=ROOT)
    args = parser.parse_args()
    cache = args.output.resolve() / "build"
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / ARCHIVE
    if args.archive:
        path = args.archive.resolve()
        if path.name != ARCHIVE:
            parser.error("Expected filename: " + ARCHIVE)
    elif not path.exists():
        download = path.with_suffix(".part")
        urlretrieve(URL, download)
        verify_archive(download)
        download.replace(path)
    verify_archive(path)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--onefile",
            "--windowed",
            "--name",
            "MirrorFlow",
            "--specpath",
            str(cache),
            "--workpath",
            str(cache),
            "--distpath",
            str(cache.parent / "dist"),
            "--add-data",
            f"{path};.",
            "--exclude-module",
            "matplotlib",
            "--exclude-module",
            "pandas",
            "--exclude-module",
            "scipy",
            "--exclude-module",
            "IPython",
            str(ROOT / "studio.py"),
        ],
        check=True,
        cwd=ROOT,
    )


if __name__ == "__main__":
    main()
