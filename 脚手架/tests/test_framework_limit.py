import importlib.util
import json
import pathlib
import tempfile
import unittest
import warnings


BASE = pathlib.Path(__file__).resolve().parents[1]
warnings.simplefilter("error", ResourceWarning)


def load_guard():
    spec = importlib.util.spec_from_file_location("qunce_guard", BASE / "bin/guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FrameworkLimitRegressionTest(unittest.TestCase):
    def test_unresolved_framework_is_a_recorded_non_blocking_mine(self):
        guard = load_guard()
        with tempfile.TemporaryDirectory() as td:
            guard.ROOT = td
            run = "test-run"
            run_dir = pathlib.Path(td) / "runs" / run
            run_dir.mkdir(parents=True)
            guard.init(run)
            (run_dir / "framework_critique.md").write_text(
                "### 总判断\n- 分支划分是否可用：否\n- 风险：B1/B2 边界仍重叠\n",
                encoding="utf-8",
            )

            guard.framework_unresolved(run, str(run_dir / "framework_critique.md"))

            state = json.loads((run_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(state["status"], "running")
            self.assertTrue(state["mine_flags"]["needs_framework_unresolved_mine"])
            self.assertIn("B1/B2 边界仍重叠", state["framework_unresolved"]["summary"])

    def test_v03_orchestrator_replaces_framework_loop_with_hat_flow(self):
        hermes = (BASE / "HERMES.md").read_text(encoding="utf-8")
        self.assertNotIn("call.sh framework_critique", hermes)
        self.assertNotIn("call.sh research_check", hermes)
        self.assertNotIn("call.sh adv_", hermes)
        self.assertIn("call.sh hat_white", hermes)
        self.assertIn("call.sh hat_black", hermes)
        self.assertIn("call.sh hat_yellow", hermes)
        self.assertIn("call.sh hat_green", hermes)

    def test_unresolved_mine_is_enforced_at_delivery(self):
        assemble = (BASE / "bin/assemble.py").read_text(encoding="utf-8")
        synth = (BASE / "prompts/synth.md").read_text(encoding="utf-8")
        call = (BASE / "bin/call.sh").read_text(encoding="utf-8")
        self.assertIn("needs_framework_unresolved_mine", assemble)
        self.assertIn("框架风险未收敛", assemble)
        self.assertIn("needs_framework_unresolved_mine", synth)
        self.assertIn("框架风险未收敛", synth)
        self.assertIn("needs_framework_unresolved_mine", call)
        self.assertIn("框架风险未收敛", call)


if __name__ == "__main__":
    unittest.main()
