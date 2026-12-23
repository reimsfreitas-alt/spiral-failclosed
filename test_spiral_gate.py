import json
import tempfile
import unittest
from pathlib import Path

from spiral_gate import ALLOW, BLOCK, NEEDS_APPROVAL, Gate, Rule, verify_log

READ = Rule("read_file", owner="ana", assumption="read-only, local sandbox", approved_on="2026-12-09")
SEND = Rule("send_email", writes=True, max_calls=2, owner="ana",
            assumption="only to customers who asked", approved_on="2026-12-09")
PAY = Rule("pay", writes=True, max_spend=100.0, owner="ana",
           assumption="refunds only", approved_on="2026-12-09")


class GateTests(unittest.TestCase):
    def test_unknown_tool_is_blocked(self):
        self.assertEqual(Gate([READ]).check({"tool": "delete_db"}).status, BLOCK)

    def test_missing_tool_name_is_blocked(self):
        self.assertEqual(Gate([READ]).check({}).status, BLOCK)

    def test_read_tool_allowed(self):
        self.assertEqual(Gate([READ]).check({"tool": "read_file"}).status, ALLOW)

    def test_write_tool_without_approval_path_needs_approval(self):
        self.assertEqual(Gate([SEND]).check({"tool": "send_email"}).status, NEEDS_APPROVAL)

    def test_write_tool_with_human_yes_is_allowed(self):
        g = Gate([SEND], approver=lambda a: True)
        self.assertEqual(g.check({"tool": "send_email"}).status, ALLOW)

    def test_write_tool_with_human_no_is_blocked(self):
        g = Gate([SEND], approver=lambda a: False)
        self.assertEqual(g.check({"tool": "send_email"}).status, BLOCK)

    def test_call_limit(self):
        g = Gate([SEND], approver=lambda a: True)
        self.assertEqual(g.check({"tool": "send_email"}).status, ALLOW)
        self.assertEqual(g.check({"tool": "send_email"}).status, ALLOW)
        self.assertEqual(g.check({"tool": "send_email"}).status, BLOCK)

    def test_spend_limit(self):
        g = Gate([PAY], approver=lambda a: True)
        self.assertEqual(g.check({"tool": "pay", "cost": 60}).status, ALLOW)
        self.assertEqual(g.check({"tool": "pay", "cost": 60}).status, BLOCK)

    def test_rule_without_owner_or_assumption_is_blocked(self):
        bad = Rule("read_file")
        self.assertEqual(Gate([bad]).check({"tool": "read_file"}).status, BLOCK)

    def test_approver_crash_fails_closed(self):
        def boom(_):
            raise RuntimeError("approval service down")
        g = Gate([SEND], approver=boom)
        self.assertEqual(g.check({"tool": "send_email"}).status, BLOCK)

    def test_run_raises_when_not_allowed_and_does_not_call_fn(self):
        called = []
        with self.assertRaises(PermissionError):
            Gate([READ]).run({"tool": "send_email"}, lambda **k: called.append(1))
        self.assertEqual(called, [])

    def test_run_calls_fn_when_allowed(self):
        out = Gate([READ]).run({"tool": "read_file", "args": {"x": 5}}, lambda x: x * 2)
        self.assertEqual(out, 10)

    def test_every_decision_is_logged_with_reason_owner_assumption(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "decisions.jsonl"
            g = Gate([READ], log_path=str(log))
            g.check({"tool": "read_file"})
            g.check({"tool": "nope"})
            rows = [json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual([r["status"] for r in rows], [ALLOW, BLOCK])
            self.assertEqual(rows[0]["owner"], "ana")
            self.assertTrue(rows[0]["assumption"])
            self.assertIn("default deny", rows[1]["reason"])


class BypassTests(unittest.TestCase):
    """Inputs an agent could use to get past a limit or an approval."""

    def test_nan_infinite_or_negative_cost_is_blocked(self):
        g = Gate([PAY], approver=lambda a: True)
        for cost in (float("nan"), "nan", float("inf"), -1, -10**9):
            self.assertEqual(g.check({"tool": "pay", "cost": cost}).status, BLOCK, cost)
        self.assertEqual(g.check({"tool": "pay", "cost": 101}).status, BLOCK)

    def test_only_a_real_true_approves(self):
        for answer in ("no", "False", 1, [0], object()):
            g = Gate([SEND], approver=lambda a, answer=answer: answer)
            self.assertEqual(g.check({"tool": "send_email"}).status, BLOCK, repr(answer))

    def test_log_chain_detects_edit_and_removal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.jsonl"
            g = Gate([READ], log_path=str(path))
            for tool in ("read_file", "delete_db", "read_file"):
                g.check({"tool": tool})
            self.assertEqual(verify_log(str(path)), (True, 3))
            lines = path.read_text().splitlines()
            path.write_text("\n".join([lines[0], lines[1].replace("blocked", "allowed"), lines[2]]) + "\n")
            self.assertFalse(verify_log(str(path))[0])
            path.write_text("\n".join([lines[0], lines[2]]) + "\n")
            self.assertFalse(verify_log(str(path))[0])


if __name__ == "__main__":
    unittest.main()
