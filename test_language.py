import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import studio
from translations import english


class LanguageTests(unittest.TestCase):
    def test_log_keeps_filenames_and_coordinates(self):
        self.assertEqual(english("已保存 目录/结束.json"), "Saved 目录/结束.json")
        self.assertEqual(
            english("第 2 轮   ·   5  找图点击"), "Loop 2   ·   5  Find and tap"
        )
        self.assertEqual(english("未命中 0.824 → 下一步"), "No match 0.824 → Next step")

    def test_language_switch_keeps_script_and_draft(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "MirrorFlow.json"
            path.write_text('{"max_fps": 30, "other": true}', encoding="utf8")
            with (
                patch.object(studio, "CONFIG", path),
                patch.object(studio, "TOOLS", Path(temp)),
            ):
                app = studio.Studio()
                app.withdraw()
                try:
                    app.rows = [{"动作": "等待", "时长ms": "250"}]
                    app.render(0)
                    app.update()
                    app.vars["时长ms"].set("450")
                    app.vars_cfg["max_fps"].set("45")
                    app.dirty = True
                    app.choose_language("en")
                    self.assertEqual(app.tree.item("0", "values")[0], "Wait")
                    self.assertEqual(app.index(), 0)
                    self.assertEqual(app.op.get(), "等待")
                    self.assertEqual(app.vars["时长ms"].get(), "450")
                    self.assertEqual(app.rows[0]["时长ms"], "250")
                    self.assertTrue(app.dirty)
                    self.assertEqual(app.values()["max_fps"], 45)
                    self.assertEqual(
                        json.loads(path.read_text(encoding="utf8")),
                        {"max_fps": 30, "other": True, "language": "en"},
                    )
                    app.edit("update")
                    app.choose_language("zh")
                    self.assertEqual(app.rows, [{"动作": "等待", "时长ms": "450"}])
                    self.assertEqual(app.tree.item("0", "values")[0], "等待")
                finally:
                    app.destroy()
