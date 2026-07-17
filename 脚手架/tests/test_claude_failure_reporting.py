import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest


BASE = pathlib.Path(__file__).resolve().parents[1]


VALID_SYNTH = """# 附件

## 红帽适配审计
测试产物只验证调用路径，不提供真实建议，也不改变群策决策流程。

# 薄包

## 炸雷通报
synth 降级：Claude 调用失败，改用 gpt-5.6-sol high 收口；原因见 runtime/claude/synth-r1.log。
"""


class ClaudeFailureReportingTest(unittest.TestCase):
    def make_scaffold(self, claude_stderr="", claude_exit=0):
        td = tempfile.TemporaryDirectory()
        root = pathlib.Path(td.name) / "scaffold"
        (root / "bin").mkdir(parents=True)
        (root / "prompts").mkdir()
        (root / "ledgers").mkdir()
        for name in ("call.sh", "guard.py", "count.py", "ledger.py"):
            shutil.copy2(BASE / "bin" / name, root / "bin" / name)
        shutil.copy2(BASE / "prompts/synth.md", root / "prompts/synth.md")
        shutil.copy2(BASE / "ledgers/mines.json", root / "ledgers/mines.json")
        shutil.copy2(BASE / "ledgers/defaults.json", root / "ledgers/defaults.json")

        run = "test-run"
        run_dir = root / "runs" / run
        run_dir.mkdir(parents=True)
        (run_dir / "question.md").write_text("# 原始问题快照\n测试", encoding="utf-8")
        (run_dir / "opening.md").write_text(
            "## 帽子调用计划\n"
            "- 白帽: skip — 测试不调用\n"
            "- 黑帽: skip — 测试不调用\n"
            "- 黄帽: skip — 测试不调用\n"
            "- 绿帽: skip — 测试不调用\n",
            encoding="utf-8",
        )
        (run_dir / "aggregate.md").write_text(
            "## 蓝帽裁决稿\n本文件只用于验证 synth 路由。",
            encoding="utf-8",
        )
        subprocess.run(
            ["python3", str(root / "bin/guard.py"), "init", run],
            check=True,
            capture_output=True,
        )

        fake_home = pathlib.Path(td.name) / "fake-home"
        fake_bin = fake_home / ".local/bin"
        fake_bin.mkdir(parents=True)
        claude_calls = pathlib.Path(td.name) / "claude-calls.txt"
        codex_calls = pathlib.Path(td.name) / "codex-calls.txt"
        codex_prompt = pathlib.Path(td.name) / "codex-prompt.txt"

        claude = fake_bin / "claude"
        claude.write_text(
            "#!/bin/sh\n"
            f"printf 'claude-call\\n' >> '{claude_calls}'\n"
            f"printf '%s' '{claude_stderr}' >&2\n"
            + (f"exit {claude_exit}\n" if claude_exit else f"printf '%s\\n' '{VALID_SYNTH}'\n"),
            encoding="utf-8",
        )
        claude.chmod(0o755)

        codex = fake_bin / "codex"
        codex.write_text(
            "#!/bin/sh\n"
            f"printf 'codex-call\\n' >> '{codex_calls}'\n"
            "last=''\n"
            "for arg in \"$@\"; do last=\"$arg\"; done\n"
            f"printf '%s\\n' \"$last\" > '{codex_prompt}'\n"
            f"printf '%s\\n' '{VALID_SYNTH}'\n",
            encoding="utf-8",
        )
        codex.chmod(0o755)

        env = os.environ.copy()
        env["HOME"] = str(fake_home)
        env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
        self.addCleanup(td.cleanup)
        return root, run, run_dir, claude_calls, codex_calls, codex_prompt, env

    def run_synth(self, root, run, run_dir, env):
        return subprocess.run(
            [
                "bash",
                str(root / "bin/call.sh"),
                "synth",
                run,
                "3",
                str(run_dir / "synth_raw.md"),
                str(run_dir / "opening.md"),
                str(run_dir / "aggregate.md"),
            ],
            cwd=root,
            env=env,
            text=True,
            capture_output=True,
        )

    def test_failed_claude_keeps_stderr_and_falls_back_with_neutral_notice(self):
        root, run, run_dir, _, codex_calls, codex_prompt, env = self.make_scaffold(
            "rate limit exceeded\n", 7
        )
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)

        log = run_dir / "runtime/claude/synth-r1.log"
        self.assertEqual(log.read_text(encoding="utf-8"), "rate limit exceeded\n")
        self.assertEqual(codex_calls.read_text(encoding="utf-8"), "codex-call\n")

        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertTrue(state["claude_degraded"])
        self.assertEqual(state["claude_failure"]["log"], "runtime/claude/synth-r1.log")
        self.assertEqual(state["claude_failure"]["classification"], "疑似额度/频率限制")

        mines = json.loads((root / "ledgers/mines.json").read_text(encoding="utf-8"))["mines"]
        mine = mines[-1]
        self.assertEqual(mine["source_run"], run)
        self.assertIn("Claude 调用失败", mine["desc"])
        self.assertIn("疑似额度/频率限制", mine["desc"])
        self.assertIn("原因见 runtime/claude/synth-r1.log", mine["desc"])
        self.assertNotIn("限额满", mine["desc"])

        active_mines = (run_dir / "active_mines.md").read_text(encoding="utf-8")
        self.assertIn("Claude 调用失败", active_mines)
        self.assertIn("原因见 runtime/claude/synth-r1.log", active_mines)
        self.assertNotIn("限额满", active_mines)

        prompt = codex_prompt.read_text(encoding="utf-8")
        self.assertIn("Claude 调用失败", prompt)
        self.assertIn("runtime/claude/synth-r1.log", prompt)
        self.assertNotIn("限额满", prompt)

    def test_failure_classification_only_uses_saved_stderr(self):
        cases = (
            ("quota exceeded\n", "疑似额度/频率限制"),
            ("authentication required\n", "疑似登录/认证问题"),
            ("request timeout\n", "疑似超时"),
            ("connection closed\n", "原因未分类"),
        )
        for stderr, expected in cases:
            with self.subTest(stderr=stderr):
                root, run, run_dir, _, _, _, env = self.make_scaffold(stderr, 9)
                result = self.run_synth(root, run, run_dir, env)
                self.assertEqual(result.returncode, 0, result.stderr)
                state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
                self.assertEqual(state["claude_failure"]["classification"], expected)

    def test_successful_claude_stays_on_claude(self):
        root, run, run_dir, claude_calls, codex_calls, _, env = self.make_scaffold()
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(claude_calls.read_text(encoding="utf-8"), "claude-call\n")
        self.assertFalse(codex_calls.exists())
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertFalse(state["claude_degraded"])
        self.assertNotIn("claude_failure", state)

    def test_templates_do_not_claim_claude_quota_without_evidence(self):
        guard = (BASE / "bin/guard.py").read_text(encoding="utf-8")
        mines = (BASE / "ledgers/mines.json").read_text(encoding="utf-8")
        readme = (BASE / "README_运行指南.md").read_text(encoding="utf-8")
        self.assertNotIn("Claude 限额满", guard)
        self.assertNotIn("Claude 限额满", mines)
        self.assertNotIn("限额满", readme)
        self.assertIn("真实错误日志", readme)


if __name__ == "__main__":
    unittest.main()
