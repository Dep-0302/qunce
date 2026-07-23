import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest


BASE = pathlib.Path(__file__).resolve().parents[1]


class LengthToleranceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.temp.name) / "scaffold"
        (self.root / "bin").mkdir(parents=True)
        (self.root / "ledgers").mkdir()
        for name in ("assemble.py", "guard.py"):
            shutil.copy2(BASE / "bin" / name, self.root / "bin" / name)
        for name in ("mines.json", "defaults.json"):
            shutil.copy2(BASE / "ledgers" / name, self.root / "ledgers" / name)
        self.run = "length-test"
        self.run_dir = self.root / "runs" / self.run
        self.run_dir.mkdir(parents=True)
        subprocess.run(
            ["python3", str(self.root / "bin/guard.py"), "init", self.run],
            check=True,
            capture_output=True,
        )

    def tearDown(self):
        self.temp.cleanup()

    def synth(self, target_chars):
        attachment = """# 附件
## 分歧图
- 测试占位。
## 假设台账
- [bet] 测试占位。
"""
        body = """# 薄包
## 包头
- 原始问题: 长度策略测试
- 发起时间: 2026-07-22 00:00
## 摘要
结构完整。
## 决策单
本包无需裁决。
"""
        compact = len("".join(body.split()))
        self.assertLess(compact, target_chars)
        raw = attachment + body + ("甲" * (target_chars - compact))
        path = self.run_dir / "synth_raw.md"
        path.write_text(raw, encoding="utf-8")
        return path

    def assemble(self, target_chars):
        return subprocess.run(
            [
                "python3",
                str(self.root / "bin/assemble.py"),
                self.run,
                str(self.synth(target_chars)),
            ],
            cwd=self.root,
            text=True,
            capture_output=True,
        )

    def state(self):
        return json.loads((self.run_dir / "state.json").read_text(encoding="utf-8"))

    def test_799_passes_without_expansion_or_notice(self):
        result = self.assemble(799)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.state()["body_length_status"], "normal")
        self.assertNotIn("长度提示", (self.run_dir / "薄包.md").read_text(encoding="utf-8"))

    def test_900_passes_at_target(self):
        result = self.assemble(900)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.state()["body_length_status"], "normal")

    def test_901_to_1000_passes_with_notice(self):
        for chars in (901, 1000):
            with self.subTest(chars=chars):
                result = self.assemble(chars)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("带提示通过", result.stdout)
                self.assertEqual(self.state()["body_length_status"], "tolerance")
                self.assertIn("长度提示", (self.run_dir / "薄包.md").read_text(encoding="utf-8"))

    def test_over_1000_requests_one_compression_then_delivers_marked(self):
        first = self.assemble(1001)
        self.assertEqual(first.returncode, 2, first.stdout + first.stderr)
        self.assertIn("自动压缩一次", first.stdout)
        self.assertTrue(self.state()["body_compression_attempted"])

        second = self.assemble(1001)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.state()["body_length_status"], "overlong_delivered")
        self.assertIn("正文偏长", (self.run_dir / "薄包.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
