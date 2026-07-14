import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest


BASE = pathlib.Path(__file__).resolve().parents[1]


def load_hat_plan():
    path = BASE / "bin/hat_plan.py"
    spec = importlib.util.spec_from_file_location("qunce_hat_plan", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class HatPlanTest(unittest.TestCase):
    def write_opening(self, text):
        td = tempfile.TemporaryDirectory()
        path = pathlib.Path(td.name) / "opening.md"
        path.write_text(text, encoding="utf-8")
        self.addCleanup(td.cleanup)
        return path

    def test_parse_complete_plan(self):
        hat_plan = load_hat_plan()
        path = self.write_opening(
            "## 帽子调用计划\n"
            "- 白帽: run — 需要核价格\n"
            "- 黑帽: run — 需要找失败条件\n"
            "- 黄帽: skip — 已知收益清楚\n"
            "- 绿帽: skip — 不存在伪二选一\n"
        )
        self.assertEqual(
            hat_plan.parse_plan(path),
            {"white": "run", "black": "run", "yellow": "skip", "green": "skip"},
        )

    def test_rejects_missing_hat(self):
        hat_plan = load_hat_plan()
        path = self.write_opening(
            "## 帽子调用计划\n"
            "- 白帽: run — 需要核事实\n"
            "- 黑帽: run — 需要核风险\n"
            "- 黄帽: skip — 不需要\n"
        )
        with self.assertRaisesRegex(ValueError, "缺少帽子"):
            hat_plan.parse_plan(path)

    def test_rejects_invalid_status(self):
        hat_plan = load_hat_plan()
        path = self.write_opening(
            "## 帽子调用计划\n"
            "- 白帽: maybe — 不确定\n"
            "- 黑帽: run — 需要\n"
            "- 黄帽: skip — 不需要\n"
            "- 绿帽: skip — 不需要\n"
        )
        with self.assertRaisesRegex(ValueError, "非法状态"):
            hat_plan.parse_plan(path)


class HatPromptContractTest(unittest.TestCase):
    def test_each_hat_has_a_unique_output_header(self):
        expected = {
            "hat_white.md": "## 白帽证据卡",
            "hat_black.md": "## 黑帽反证卡",
            "hat_yellow.md": "## 黄帽价值卡",
            "hat_green.md": "## 绿帽替代卡",
        }
        for filename, header in expected.items():
            with self.subTest(filename=filename):
                text = (BASE / "prompts" / filename).read_text(encoding="utf-8")
                self.assertIn(header, text)

    def test_opener_defines_four_hat_plan_without_legacy_view_matrix(self):
        text = (BASE / "prompts/opener.md").read_text(encoding="utf-8")
        self.assertIn("## 帽子调用计划", text)
        for hat in ("白帽", "黑帽", "黄帽", "绿帽"):
            self.assertIn(f"- {hat}: run|skip", text)
        self.assertNotIn("历史 / 反方 / 边界", text)
        self.assertNotIn("框架批判席", text)

    def test_opener_only_inherits_defaults_relevant_to_current_question(self):
        text = (BASE / "prompts/opener.md").read_text(encoding="utf-8")
        self.assertIn("只继承与当前问题直接相关的默认约束", text)
        self.assertIn("无关历史条目不得输出", text)


class CallRuntimeTest(unittest.TestCase):
    def make_scaffold(self, fake_output):
        td = tempfile.TemporaryDirectory()
        root = pathlib.Path(td.name) / "scaffold"
        (root / "bin").mkdir(parents=True)
        (root / "prompts").mkdir()
        (root / "ledgers").mkdir()
        for name in ("call.sh", "guard.py", "count.py", "ledger.py"):
            shutil.copy2(BASE / "bin" / name, root / "bin" / name)
        shutil.copy2(BASE / "prompts/hat_white.md", root / "prompts/hat_white.md")
        shutil.copy2(BASE / "ledgers/mines.json", root / "ledgers/mines.json")
        shutil.copy2(BASE / "ledgers/defaults.json", root / "ledgers/defaults.json")

        run = "test-run"
        run_dir = root / "runs" / run
        run_dir.mkdir(parents=True)
        (run_dir / "question.md").write_text("# 原始问题快照\n测试", encoding="utf-8")
        (run_dir / "opening.md").write_text("## 帽子调用计划\n- 白帽: run — 测试\n", encoding="utf-8")
        subprocess.run(["python3", str(root / "bin/guard.py"), "init", run], check=True, capture_output=True)

        fake_home = pathlib.Path(td.name) / "fake-home"
        fake_bin = fake_home / ".local/bin"
        fake_bin.mkdir(parents=True)
        calls_file = pathlib.Path(td.name) / "agy-calls.txt"
        agy = fake_bin / "agy"
        agy.write_text(
            "#!/bin/sh\n"
            f"printf 'call %s\\n' \"$*\" >> '{calls_file}'\n"
            "prev=''\n"
            "for arg in \"$@\"; do\n"
            "  if [ \"$prev\" = \"--log-file\" ]; then printf 'fake agy log\\n' > \"$arg\"; fi\n"
            "  prev=\"$arg\"\n"
            "done\n"
            f"printf '%s\\n' '{fake_output}'\n",
            encoding="utf-8",
        )
        agy.chmod(0o755)
        env = os.environ.copy()
        env["HOME"] = str(fake_home)
        env["PATH"] = str(fake_bin) + os.pathsep + env["PATH"]
        self.addCleanup(td.cleanup)
        return root, run, run_dir, calls_file, env

    def run_hat(self, root, run, run_dir, env):
        return subprocess.run(
            [
                "bash",
                str(root / "bin/call.sh"),
                "hat_white",
                run,
                "2",
                str(run_dir / "hats/white.md"),
                str(run_dir / "opening.md"),
            ],
            cwd=root,
            env=env,
            text=True,
            capture_output=True,
        )

    def test_success_is_atomic_and_reused_without_double_count(self):
        root, run, run_dir, calls_file, env = self.make_scaffold(
            "## 白帽证据卡\n### 已核证据\n- NO_VERIFIABLE_EVIDENCE：测试环境没有外部事实来源，因此明确保留未知，不生成推荐或排序。"
        )
        first = self.run_hat(root, run, run_dir, env)
        self.assertEqual(first.returncode, 0, first.stderr)
        out = run_dir / "hats/white.md"
        self.assertTrue(out.exists())
        self.assertTrue(pathlib.Path(str(out) + ".done").exists())
        self.assertFalse(list(out.parent.glob("white.md.tmp.*")))

        second = self.run_hat(root, run, run_dir, env)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn("复用已完成", second.stdout + second.stderr)
        self.assertEqual(calls_file.read_text(encoding="utf-8").count("call"), 1)
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"]["gemini"], 1)

    def test_wrong_hat_header_is_rejected_without_counting(self):
        root, run, run_dir, calls_file, env = self.make_scaffold(
            "## 错误标题\n内容足够长但职责不匹配，因此即使长度满足要求，也必须因为缺少白帽证据卡固定标题而被拒绝。"
        )
        result = self.run_hat(root, run, run_dir, env)
        self.assertEqual(result.returncode, 2)
        out = run_dir / "hats/white.md"
        self.assertFalse(out.exists())
        self.assertFalse(pathlib.Path(str(out) + ".done").exists())
        state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["calls"]["gemini"], 0)

    def test_gemini_hat_uses_explicit_model_and_separate_log(self):
        root, run, run_dir, calls_file, env = self.make_scaffold(
            "## 白帽证据卡\n### 已核证据\n- NO_VERIFIABLE_EVIDENCE：本测试只验证调用参数与日志分离，不生成外部事实。"
        )
        env["QC_HAT_MODEL"] = "Gemini Test Hat"
        result = self.run_hat(root, run, run_dir, env)
        self.assertEqual(result.returncode, 0, result.stderr)
        call = calls_file.read_text(encoding="utf-8")
        self.assertIn("--model Gemini Test Hat", call)
        self.assertIn("--log-file", call)
        logs = list((run_dir / "runtime" / "agy").glob("hat_white-r1-*.log"))
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0].read_text(encoding="utf-8"), "fake agy log\n")
        body = (run_dir / "hats/white.md").read_text(encoding="utf-8")
        self.assertNotIn("fake agy log", body)

    def test_call_contract_keeps_claude_fallback_and_running_lock(self):
        text = (BASE / "bin/call.sh").read_text(encoding="utf-8")
        for seat in ("hat_white", "hat_black", "hat_yellow", "hat_green"):
            self.assertIn(seat, text)
        self.assertIn("gpt-5.6-sol", text)
        self.assertIn("model_reasoning_effort=high", text)
        self.assertIn("QC_TEST_SYNTH_WITH_GPT", text)
        self.assertIn(".lockdir", text)
        self.assertIn("input_sha256", text)
        self.assertIn('agy --model "$QC_HAT_MODEL"', text)
        self.assertIn('agy --model "$QC_RESEARCH_MODEL"', text)
        self.assertIn('agy --model "$QC_FRAMEWORK_MODEL"', text)
        self.assertIn('agy --model "$QC_ADV_GEMINI_MODEL"', text)


class SixHatFlowTest(unittest.TestCase):
    def test_hermes_runs_white_before_parallel_black_yellow_green(self):
        hermes = (BASE / "HERMES.md").read_text(encoding="utf-8")
        self.assertIn("hat_plan.py enabled", hermes)
        white = hermes.index("call.sh hat_white")
        black = hermes.index("call.sh hat_black")
        yellow = hermes.index("call.sh hat_yellow")
        green = hermes.index("call.sh hat_green")
        aggregate = hermes.index("call.sh aggregate")
        synth = hermes.index("call.sh synth")
        self.assertLess(white, black)
        self.assertLess(white, yellow)
        self.assertLess(white, green)
        self.assertLess(max(black, yellow, green), aggregate)
        self.assertLess(aggregate, synth)
        self.assertNotIn("call.sh framework_critique", hermes)
        self.assertNotIn("call.sh research_check", hermes)
        self.assertNotIn("call.sh adv_", hermes)

    def test_blue_and_red_prompts_have_separate_contracts(self):
        aggregate = (BASE / "prompts/aggregate.md").read_text(encoding="utf-8")
        synth = (BASE / "prompts/synth.md").read_text(encoding="utf-8")
        for header in ("## 蓝帽裁决稿", "## 证据强度", "## 前置红帽复核"):
            self.assertIn(header, aggregate)
        self.assertIn("终审红帽", synth)
        self.assertIn("[fit-checked]", synth)
        self.assertIn("gpt-5.6-sol high", synth)

    def test_guard_marks_a_planned_hat_that_did_not_finish(self):
        guard_path = BASE / "bin/guard.py"
        spec = importlib.util.spec_from_file_location("qunce_guard_v03", guard_path)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        with tempfile.TemporaryDirectory() as td:
            guard.ROOT = td
            run = "test-run"
            run_dir = pathlib.Path(td) / "runs" / run
            run_dir.mkdir(parents=True)
            guard.init(run)
            (run_dir / "opening.md").write_text(
                "## 帽子调用计划\n"
                "- 白帽: run — 需要事实\n"
                "- 黑帽: skip — 不需要\n"
                "- 黄帽: skip — 不需要\n"
                "- 绿帽: skip — 不需要\n",
                encoding="utf-8",
            )
            state = guard.load(run)
            guard.check_roles(run, state)
            state = guard.load(run)
            self.assertTrue(state["mine_flags"]["needs_hat_gap_mine"])
            self.assertEqual(state["missing_hats"], ["white"])

            hats_dir = run_dir / "hats"
            hats_dir.mkdir()
            (hats_dir / "white.md").write_text("## 白帽证据卡\n完成", encoding="utf-8")
            (hats_dir / "white.md.done").write_text("seat=hat_white\n", encoding="utf-8")
            state = guard.load(run)
            guard.check_roles(run, state)
            state = guard.load(run)
            self.assertFalse(state["mine_flags"]["needs_hat_gap_mine"])
            self.assertEqual(state["missing_hats"], [])

    def test_assemble_enforces_hat_gap_mine(self):
        assemble = (BASE / "bin/assemble.py").read_text(encoding="utf-8")
        self.assertIn("needs_hat_gap_mine", assemble)
        self.assertIn("帽子缺席", assemble)


if __name__ == "__main__":
    unittest.main()
