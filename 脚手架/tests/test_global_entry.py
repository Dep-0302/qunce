import pathlib
import unittest


BASE = pathlib.Path(__file__).resolve().parents[1]
ENTRY = BASE / "integrations/qunce/SKILL.md"
RUNTIME = "$QUNCE_ROOT/HERMES.md"


class GlobalEntryContractTest(unittest.TestCase):
    def entry(self):
        self.assertTrue(ENTRY.is_file(), f"缺全域入口真源: {ENTRY}")
        return ENTRY.read_text(encoding="utf-8")

    def test_two_user_trigger_forms_are_explicit(self):
        text = self.entry()
        self.assertIn("用群策帮我<问题>", text)
        self.assertIn("<问题>用群策处理", text)
        self.assertIn("仅提到“群策”", text)
        self.assertIn("不得触发", text)

    def test_entry_points_to_one_runtime_source(self):
        text = self.entry()
        self.assertIn(RUNTIME, text)
        self.assertIn("单一运行真源", text)
        self.assertIn("禁止一人模拟多视角", text)

    def test_entry_preserves_thinking_execution_boundary(self):
        text = self.entry()
        self.assertIn("不自动进入群力", text)
        self.assertIn("[fit-checked]", text)


if __name__ == "__main__":
    unittest.main()
