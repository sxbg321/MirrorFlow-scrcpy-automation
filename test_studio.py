import json
import threading
import unittest
from pathlib import Path

from PIL import Image

from studio import BASE, check, command, encode, execute, fit_video, match


class MirrorFlowTests(unittest.TestCase):
    def test_fit(self):
        self.assertEqual(fit_video((864, 1920), (540, 960)), (432, 960))
        self.assertEqual(fit_video((1920, 864), (540, 960)), (540, 243))

    def test_command(self):
        args = command(Path("scrcpy"), "mock", "test", BASE)
        self.assertIn("--window-height=960", args)
        self.assertFalse(any(arg.startswith("--window-width") for arg in args))
        self.assertNotIn("--no-window-aspect-ratio-lock", args)

    def test_jump(self):
        doc = json.loads(Path(__file__).with_name("example.json").read_text("utf-8"))
        log = []
        execute(
            doc["steps"],
            doc["size"],
            doc["loops"],
            lambda: Image.new("RGB", (108, 240)),
            self.fail,
            log.append,
            threading.Event(),
            dry=True,
        )
        self.assertEqual(
            [line.split("·")[1].strip().split()[0] for line in log], ["1", "2", "4"]
        )

    def test_reject_bad_coordinate(self):
        with self.assertRaises(ValueError):
            check([{"动作": "点击", "X": "100", "Y": "25"}], (100, 200), 1)

    def test_match_and_tap(self):
        screen = Image.new("RGB", (100, 200))
        screen.paste("white", (40, 50, 48, 54))
        template = screen.crop((38, 48, 50, 56))
        score, x, y = match(screen, template)
        self.assertGreater(score, 0.99)
        self.assertEqual((x, y), (44, 52))
        rows = [
            {
                "动作": "找图点击",
                "图片": encode(template),
                "阈值": "0.95",
                "超时ms": "0",
                "未找到": "结束",
            }
        ]
        sent = []
        execute(
            rows,
            screen.size,
            1,
            lambda: screen,
            lambda *args: sent.append(args),
            lambda _: None,
            threading.Event(),
        )
        self.assertEqual(sent, [("tap", 44, 52)])

    def test_dry_run_does_not_tap(self):
        rows = [{"动作": "点击", "X": "50", "Y": "50"}]
        sent = []
        execute(
            rows,
            (100, 200),
            1,
            lambda: Image.new("RGB", (50, 100)),
            lambda *a: sent.append(a),
            lambda _: None,
            threading.Event(),
            dry=True,
        )
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
