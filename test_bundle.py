import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import bundled_tools as tools


class PortableTests(unittest.TestCase):
    def test_install_repair_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / tools.ARCHIVE
            with zipfile.ZipFile(archive, "w") as package:
                for name in ("adb.exe", "scrcpy.exe", "scrcpy-server"):
                    package.writestr(f"{tools.FOLDER}/{name}", name.encode())
            with self.assertRaises(ValueError):
                tools.install(archive, root)
            self.assertFalse((root / "runtime").exists())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            with patch.object(tools, "SHA256", digest):
                path = tools.install(archive, root)
                (path / "adb.exe").write_bytes(b"bad.exe")
                (path / "local.txt").write_text("keep")
                tools.install(archive, root)
                self.assertEqual((path / "adb.exe").read_bytes(), b"adb.exe")
                self.assertEqual((path / "local.txt").read_text(), "keep")
                self.assertEqual(tools.discover(root), path)
                self.assertFalse(Path(tools.portable_path(root, path)).is_absolute())

    def test_default_overrides_legacy_folder_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            default = home / "runtime" / tools.FOLDER
            other = home / "custom"
            other.mkdir()
            for name in ("adb.exe", "scrcpy.exe"):
                (other / name).touch()
            config = {"folder": str(other)}
            self.assertEqual(tools.selected_folder(home, default, config), default)
            config["custom_tools"] = True
            self.assertEqual(tools.selected_folder(home, default, config), other)
            (other / "adb.exe").unlink()
            self.assertEqual(tools.selected_folder(home, default, config), default)
