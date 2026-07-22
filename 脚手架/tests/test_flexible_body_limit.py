import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import unittest


BASE = pathlib.Path(__file__).resolve().parents[1]


class FlexibleBodyLimitTest(unittest.TestCase):
    def make_scaffold(self):
        td = tempfile.TemporaryDirectory()
        root = pathlib.Path(td.name) / "scaffold"
        (root / "bin").mkdir(parents=True)
        (root / "ledgers").mkdir()
        shutil.copy2(BASE / "bin/assemble.py", root / "bin/assemble.py")
        (root / "ledgers/regression.md").write_text("# regression\n", encoding="utf-8")
        run = "test-run"
        run_dir = root / "runs" / run
        run_dir.mkdir(parents=True)
        (run_dir / "state.json").write_text(
            json.dumps(
                {
                    "status": "running",
                    "assemble_fails": 0,
                    "claude_degraded": False,
                    "mine_flags": {},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.addCleanup(td.cleanup)
        return root, run, run_dir

    @staticmethod
    def body_with_length(target):
        base = """# 薄包
## 包头
- 发起时间: 2026-07-22 00:00
## 摘要
内容完整。
## 决策单
本包无需裁决
"""
        current = len(re.sub(r"\s", "", base))
        return base + ("甲" * (target - current)) + "\n"

    def run_assemble(self, target):
        root, run, run_dir = self.make_scaffold()
        raw = run_dir / "synth_raw.md"
        raw.write_text(
            "# 附件\n## 分歧图\n- 无\n## 假设台账\n- 无\n" + self.body_with_length(target),
            encoding="utf-8",
        )
        command = ["python3", str(root / "bin/assemble.py"), run, str(raw)]
        first = subprocess.run(command, cwd=root, text=True, capture_output=True)
        return root, run_dir, command, first

    def test_900_or_less_passes_without_length_warning(self):
        _, _, _, result = self.run_assemble(900)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("容差区", result.stdout)

    def test_901_to_1000_passes_with_non_blocking_warning(self):
        for length in (901, 1000):
            with self.subTest(length=length):
                _, _, _, result = self.run_assemble(length)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("容差区", result.stdout)
                self.assertIn(str(length), result.stdout)

    def test_over_1000_requests_one_compression_then_keeps_existing_release_exit(self):
        _, run_dir, command, first = self.run_assemble(1001)
        self.assertEqual(first.returncode, 2, first.stdout + first.stderr)
        self.assertIn("柔性上限 1000", first.stdout)
        second = subprocess.run(command, cwd=run_dir.parents[1], text=True, capture_output=True)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertIn("已 FAIL 2 次", second.stdout)
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["status"], "delivered")

    def test_prompt_describes_target_and_tolerance_instead_of_hard_900(self):
        prompt = (BASE / "prompts/synth.md").read_text(encoding="utf-8")
        self.assertIn("900 字目标线", prompt)
        self.assertIn("1000 字", prompt)
        self.assertNotIn("900 字硬顶", prompt)


if __name__ == "__main__":
    unittest.main()
