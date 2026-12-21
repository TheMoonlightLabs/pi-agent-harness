import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS_DIR))

import critic_loop
import dag_check
import midwork_pulse
import surgical_edit


class TestSurgicalEdit(unittest.TestCase):
    def test_single_edit_and_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "app.py"
            p.write_text("x = 1\ny = 2\n", encoding="utf-8")
            res = surgical_edit.execute_payload(
                {"path": str(p), "root": tmp, "old_text": "y = 2", "new_text": "y = 42"}
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["total_replacements"], 1)
            self.assertIn("-y = 2", res["diff"])
            self.assertIn("+y = 42", res["diff"])
            self.assertEqual(p.read_text(encoding="utf-8"), "x = 1\ny = 42\n")

    def test_ambiguous_edit_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dup.txt"
            p.write_text("foo\nfoo\n", encoding="utf-8")
            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.execute_payload(
                    {"path": str(p), "root": tmp, "old_text": "foo", "new_text": "bar"}
                )

    def test_dry_run_does_not_mutate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "dry.txt"
            p.write_text("hello world\n", encoding="utf-8")
            res = surgical_edit.execute_payload(
                {"path": str(p), "root": tmp, "old_text": "world", "new_text": "pi", "dry_run": True}
            )
            self.assertTrue(res["dry_run"])
            self.assertEqual(p.read_text(encoding="utf-8"), "hello world\n")

    def test_root_containment_blocks_escape(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            secret = Path(outside) / "outside.txt"
            secret.write_text("secret\n", encoding="utf-8")
            with self.assertRaises(surgical_edit.SurgicalEditError):
                surgical_edit.execute_payload(
                    {"path": str(secret), "root": tmp, "old_text": "secret", "new_text": "pwned"}
                )


class TestDagCheck(unittest.TestCase):
    def test_dag_lifecycle_and_ready_frontier(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = str(Path(tmp) / "dag.json")
            dag_check.execute_action({"action": "add", "id": "t1", "title": "Build tool", "state_path": state})
            dag_check.execute_action({"action": "add", "id": "t2", "title": "Test tool", "deps": ["t1"], "state_path": state})

            ready = dag_check.execute_action({"action": "ready", "state_path": state})["ready"]
            self.assertEqual([r["id"] for r in ready], ["t1"])

            with self.assertRaises(dag_check.DagError):
                dag_check.execute_action({"action": "start", "id": "t2", "state_path": state})

            dag_check.execute_action({"action": "done", "id": "t1", "evidence": "ok", "state_path": state})
            ready2 = dag_check.execute_action({"action": "ready", "state_path": state})["ready"]
            self.assertEqual([r["id"] for r in ready2], ["t2"])


class TestCriticLoop(unittest.TestCase):
    def test_critic_passes_clean_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "clean.py"
            p.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            res = critic_loop.run_critic({"repo_dir": tmp, "test_cmd": ""})
            self.assertTrue(res["ok"])
            self.assertEqual(res["verdict"], "PASS")

    def test_critic_catches_syntax_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.py"
            p.write_text("def broken(:\n    pass\n", encoding="utf-8")
            res = critic_loop.run_critic({"repo_dir": tmp, "test_cmd": ""})
            self.assertFalse(res["ok"])
            self.assertEqual(len(res["syntax_errors"]), 1)


class TestMidworkPulse(unittest.TestCase):
    def test_pulse_due_and_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = str(Path(tmp) / "pulse.json")
            due = midwork_pulse.execute_pulse({"action": "check_due", "state_path": state})
            self.assertTrue(due["due"])

            midwork_pulse.execute_pulse({"action": "mark_checked", "note": "checked #dev", "state_path": state})
            due2 = midwork_pulse.execute_pulse({"action": "check_due", "interval_minutes": 60, "state_path": state})
            self.assertFalse(due2["due"])

            cap = midwork_pulse.execute_pulse({"action": "capture", "source": "@anvil", "idea": "Use DAG", "state_path": state})
            self.assertTrue(cap["ok"])
            self.assertEqual(cap["captured"]["id"], "idea-1")


if __name__ == "__main__":
    unittest.main()
