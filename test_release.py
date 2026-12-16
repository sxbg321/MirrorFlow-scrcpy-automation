import hashlib
import os
import shutil
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import release


def upstream(number, digest="a" * 64):
    return {
        "draft": False, "prerelease": False, "tag_name": "v" + number,
        "assets": [{
            "name": "scrcpy-win64-v" + number + ".zip",
            "state": "uploaded", "digest": "sha256:" + digest,
        }],
    }


class ReleaseTests(unittest.TestCase):
    def plan(self, number, digest="a" * 64):
        return release.update_plan("v1.2.9", upstream(number, digest), "5.9", "a" * 64)

    def test_skip_older_and_same(self):
        for number in ("5.8.9", "5.9", "5.9.0"):
            self.assertEqual(self.plan(number)[0], "skip")

    def test_no_silent_replacement(self):
        with self.assertRaises(ValueError):
            self.plan("5.9", "b" * 64)

    def test_numeric_update_and_major_review(self):
        for number in ("5.9.1", "5.10"):
            self.assertEqual(self.plan(number)[:2], ("publish", "v1.2.10"))
        self.assertEqual(self.plan("6.0")[0], "draft")
        self.assertEqual(self.plan("7.1.1")[0], "draft")

    def test_only_stable_complete_x64_assets(self):
        for field in ("draft", "prerelease"):
            with self.assertRaises(ValueError):
                release.official(dict(upstream("6.0"), **{field: True}))
        for field, value in (("state", "open"), ("name", "scrcpy-win32-v6.0.zip"),
                             ("digest", None), ("digest", "sha256:bad")):
            data = upstream("6.0")
            data["assets"][0][field] = value
            with self.assertRaises(ValueError):
                release.official(data)
        for value in ("6.0-rc1", "6.0\nmore", "6.0/extra"):
            with self.assertRaises(ValueError):
                self.plan(value)

    def test_pin_source_and_bilingual_readmes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in release.PIN_FILES:
                shutil.copyfile(Path(__file__).parent / name, root / name)
            release.pin("99.10.2", "b" * 64, root)
            source = (root / "bundled_tools.py").read_text("utf8")
            self.assertIn('VERSION = "99.10.2"', source)
            self.assertIn('SHA256 = "' + "b" * 64 + '"', source)
            for name in release.PIN_FILES[1:]:
                text = (root / name).read_text("utf8")
                for prefix in ("scrcpy ", "scrcpy-win64-v", "scrcpy/releases/tag/v"):
                    self.assertIn(prefix + "99.10.2", text)

    def simulate_upload(self, mode, corrupt=False):
        tag, number = "v1.2.10", "6.0" if mode == "draft" else "5.10"
        env = dict(GITHUB_REPOSITORY="example/repo", GITHUB_SHA="base", GITHUB_RUN_ID="21")
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), patch.dict(os.environ, env):
            path = Path("packages") / release.archive_name(tag, number)
            path.parent.mkdir()
            path.write_bytes(b"test zip")
            checksum = path.with_suffix(".zip.sha256")
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            checksum.write_text(f"{sha}  {path.name}\n", encoding="ascii")
            assets = [{"name": p.name, "digest": "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()}
                      for p in (path, checksum)]
            if corrupt:
                assets[0]["digest"] = "sha256:" + "0" * 64
            draft = dict(draft=True, id=3, name=release.title(tag, number), assets=assets,
                         tag_name=tag, target_commitish="candidate")
            replies = [{"tag_name": "v1.2.9"}, [], [draft]]

            def fake_command(*args):
                if args[:2] == ("git", "rev-parse"):
                    return "candidate"
                if args[:2] == ("git", "ls-remote") and args[-1] == "refs/heads/main":
                    return "base refs/heads/main"
                return ""

            with (patch.object(release, "pin"), patch.object(release, "api", side_effect=replies),
                  patch.object(release, "run", side_effect=fake_command) as commands):
                if corrupt:
                    with self.assertRaisesRegex(ValueError, "Uploaded files"):
                        release.publish(mode, tag, number, "a" * 64, "v1.2.9")
                else:
                    release.publish(mode, tag, number, "a" * 64, "v1.2.9")
            calls = [call.args for call in commands.call_args_list]
            self.assertTrue(any("--draft" in args for args in calls))
            live = mode == "publish" and not corrupt
            self.assertEqual(any("draft=false" in args for args in calls), live)
            self.assertEqual(any("HEAD:refs/heads/main" in args for args in calls), live)

    def test_verified_minor_release(self):
        self.simulate_upload("publish")

    def test_major_stays_draft(self):
        self.simulate_upload("draft")

    def test_corrupt_upload_never_publishes(self):
        self.simulate_upload("publish", corrupt=True)
