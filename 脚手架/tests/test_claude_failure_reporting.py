import json
import os
import pathlib
import shutil
import shlex
import subprocess
import tempfile
import time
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
    def make_scaffold(
        self,
        claude_stderr="",
        claude_stdout=None,
        claude_debug="",
        claude_exit=0,
        claude_sleep=0,
    ):
        td = tempfile.TemporaryDirectory()
        root = pathlib.Path(td.name) / "scaffold"
        (root / "bin").mkdir(parents=True)
        (root / "prompts").mkdir()
        (root / "ledgers").mkdir()
        for name in ("call.sh", "guard.py", "count.py", "ledger.py", "run_with_timeout.py"):
            source = BASE / "bin" / name
            if source.exists():
                shutil.copy2(source, root / "bin" / name)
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
        claude_pid = pathlib.Path(td.name) / "claude-pid.txt"
        codex_calls = pathlib.Path(td.name) / "codex-calls.txt"
        codex_prompt = pathlib.Path(td.name) / "codex-prompt.txt"

        claude = fake_bin / "claude"
        stdout = VALID_SYNTH if claude_stdout is None and claude_exit == 0 else (claude_stdout or "")
        claude.write_text(
            "#!/bin/sh\n"
            f"printf 'claude-call\\n' >> '{claude_calls}'\n"
            f"printf '%s\\n' \"$$\" > '{claude_pid}'\n"
            "debug_file=''\n"
            "while [ \"$#\" -gt 0 ]; do\n"
            "  if [ \"$1\" = '--debug-file' ] && [ \"$#\" -gt 1 ]; then\n"
            "    shift\n"
            "    debug_file=$1\n"
            "  fi\n"
            "  shift\n"
            "done\n"
            + (f"printf '%s' {shlex.quote(claude_debug)} > \"$debug_file\"\n" if claude_debug else "")
            + (f"sleep {claude_sleep}\n" if claude_sleep else "")
            + f"printf '%s' {shlex.quote(stdout)}\n"
            + f"printf '%s' {shlex.quote(claude_stderr)} >&2\n"
            + f"exit {claude_exit}\n",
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
        return root, run, run_dir, claude_calls, claude_pid, codex_calls, codex_prompt, env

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
            errors="replace",
            capture_output=True,
        )

    def test_failed_claude_keeps_stderr_and_falls_back_with_neutral_notice(self):
        root, run, run_dir, _, _, codex_calls, codex_prompt, env = self.make_scaffold(
            claude_stderr="rate limit exceeded\n", claude_exit=7
        )
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)

        log = run_dir / "runtime/claude/synth-r1.log"
        self.assertIn("rate limit exceeded", log.read_text(encoding="utf-8"))
        self.assertEqual(
            (run_dir / "runtime/claude/synth-r1.stderr.log").read_text(encoding="utf-8"),
            "rate limit exceeded\n",
        )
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

    def test_failure_classification_only_uses_saved_evidence(self):
        cases = (
            ("quota exceeded\n", "疑似额度/频率限制"),
            ("authentication required\n", "疑似登录/认证问题"),
            ("request timeout\n", "疑似超时"),
            ("connection closed\n", "原因未分类"),
        )
        for stderr, expected in cases:
            with self.subTest(stderr=stderr):
                root, run, run_dir, _, _, _, _, env = self.make_scaffold(
                    claude_stderr=stderr, claude_exit=9
                )
                result = self.run_synth(root, run, run_dir, env)
                self.assertEqual(result.returncode, 0, result.stderr)
                state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
                self.assertEqual(state["claude_failure"]["classification"], expected)

    def test_529_in_debug_with_empty_stderr_is_classified_and_falls_back(self):
        root, run, run_dir, _, _, codex_calls, _, env = self.make_scaffold(
            claude_debug="API Error: 529 Overloaded. This is a server-side issue. overloaded_error\n",
            claude_exit=1,
        )
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        evidence = (run_dir / "runtime/claude/synth-r1.log").read_text(encoding="utf-8")
        self.assertIn("API Error: 529 Overloaded", evidence)
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["claude_failure"]["classification"], "Claude 服务端过载（HTTP 529）")
        self.assertEqual(codex_calls.read_text(encoding="utf-8"), "codex-call\n")

    def test_model_stdout_cannot_spoof_failure_classification(self):
        root, run, run_dir, _, _, _, _, env = self.make_scaffold(
            claude_stdout="The brief discusses API Error: 529 Overloaded server-side issue.\n",
            claude_stderr="authentication required\n",
            claude_exit=1,
        )
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["claude_failure"]["classification"], "疑似登录/认证问题")
        evidence = (run_dir / "runtime/claude/synth-r1.log").read_text(encoding="utf-8")
        self.assertIn("API Error: 529", evidence)

    def test_partial_stdout_is_preserved_before_fallback_overwrite(self):
        root, run, run_dir, _, _, _, _, env = self.make_scaffold(
            claude_stdout="partial diagnostic from Claude\n",
            claude_exit=2,
        )
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        stdout_log = run_dir / "runtime/claude/synth-r1.stdout.log"
        self.assertIn("partial diagnostic", stdout_log.read_text(encoding="utf-8"))
        evidence = (run_dir / "runtime/claude/synth-r1.log").read_text(encoding="utf-8")
        self.assertIn("partial diagnostic", evidence)
        self.assertIn("# 薄包", (run_dir / "synth_raw.md").read_text(encoding="utf-8"))

    def test_timeout_is_bounded_and_falls_back(self):
        root, run, run_dir, _, claude_pid, codex_calls, _, env = self.make_scaffold(
            claude_sleep=5,
        )
        env["QC_CLAUDE_TIMEOUT_SECONDS"] = "1"
        started = time.monotonic()
        result = self.run_synth(root, run, run_dir, env)
        elapsed = time.monotonic() - started
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertLess(elapsed, 4.0)
        evidence = (run_dir / "runtime/claude/synth-r1.log").read_text(encoding="utf-8")
        self.assertIn("QC_CLAUDE_TIMEOUT_SECONDS=1", evidence)
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["claude_failure"]["classification"], "Claude 调用超时（超过配置上限）")
        self.assertEqual(codex_calls.read_text(encoding="utf-8"), "codex-call\n")
        pid = int(claude_pid.read_text(encoding="utf-8"))
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_timeout_kills_descendant_even_if_parent_exits_on_term(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            child_pid = td_path / "descendant.pid"
            parent = td_path / "parent.py"
            parent.write_text(
                "import os, signal, subprocess, sys, time\n"
                "child_code = "
                + repr(
                    "import os, signal, time\n"
                    "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                    f"open({str(child_pid)!r}, 'w').write(str(os.getpid()))\n"
                    "time.sleep(30)\n"
                )
                + "\n"
                "subprocess.Popen([sys.executable, '-c', child_code])\n"
                "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
                "time.sleep(30)\n",
                encoding="utf-8",
            )
            stdout = td_path / "stdout.log"
            stderr = td_path / "stderr.log"
            result = subprocess.run(
                [
                    "python3",
                    str(BASE / "bin/run_with_timeout.py"),
                    "--timeout-seconds",
                    "1",
                    "--stdout",
                    str(stdout),
                    "--stderr",
                    str(stderr),
                    "--cwd",
                    td,
                    "--",
                    "python3",
                    str(parent),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 124, result.stderr)
            pid = int(child_pid.read_text(encoding="utf-8"))
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)

    def test_cancelling_timeout_wrapper_kills_child_group(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = pathlib.Path(td)
            child_pid = td_path / "child.pid"
            child = td_path / "child.py"
            child.write_text(
                "import os, signal, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                f"open({str(child_pid)!r}, 'w').write(str(os.getpid()))\n"
                "time.sleep(30)\n",
                encoding="utf-8",
            )
            stdout = td_path / "stdout.log"
            stderr = td_path / "stderr.log"
            wrapper = subprocess.Popen(
                [
                    "python3",
                    str(BASE / "bin/run_with_timeout.py"),
                    "--timeout-seconds",
                    "30",
                    "--stdout",
                    str(stdout),
                    "--stderr",
                    str(stderr),
                    "--cwd",
                    td,
                    "--",
                    "python3",
                    str(child),
                ]
            )
            for _ in range(100):
                if child_pid.exists():
                    break
                time.sleep(0.02)
            self.assertTrue(child_pid.exists(), "child did not start")
            wrapper.terminate()
            self.assertEqual(wrapper.wait(timeout=5), 143)
            pid = int(child_pid.read_text(encoding="utf-8"))
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
            self.assertIn("QC_WRAPPER_SIGNAL=15", stderr.read_text(encoding="utf-8"))

    def test_call_path_does_not_fallback_after_wrapper_cancellation(self):
        call_script = (BASE / "bin/call.sh").read_text(encoding="utf-8")
        self.assertIn("grep -q '^QC_WRAPPER_SIGNAL='", call_script)
        self.assertIn("不启动 GPT 兜底", call_script)

    def test_successful_claude_stays_on_claude(self):
        root, run, run_dir, claude_calls, _, codex_calls, _, env = self.make_scaffold()
        result = self.run_synth(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(claude_calls.read_text(encoding="utf-8"), "claude-call\n")
        self.assertFalse(codex_calls.exists())
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertFalse(state["claude_degraded"])
        self.assertNotIn("claude_failure", state)
        self.assertFalse((run_dir / "runtime/claude/synth-r1.log").exists())

    def test_templates_do_not_claim_claude_quota_without_evidence(self):
        guard = (BASE / "bin/guard.py").read_text(encoding="utf-8")
        mines = (BASE / "ledgers/mines.json").read_text(encoding="utf-8")
        readme = (BASE / "README_运行指南.md").read_text(encoding="utf-8")
        self.assertNotIn("Claude 限额满", guard)
        self.assertNotIn("Claude 限额满", mines)
        self.assertNotIn("限额满", readme)
        self.assertIn("失败证据", readme)


if __name__ == "__main__":
    unittest.main()
