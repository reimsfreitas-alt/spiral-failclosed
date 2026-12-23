"""Demo: an AI agent tries six actions. The gate decides each one.

Run:  python3 demo.py
No network, no files outside the working directory, standard library only.
"""
from pathlib import Path

from spiral_gate import Gate, Rule, verify_log

RULES = [
    Rule("read_file", owner="ana", assumption="read-only, local sandbox", approved_on="2026-12-09"),
    Rule("send_email", writes=True, max_calls=2, owner="ana",
         assumption="only customers who asked to be contacted", approved_on="2026-12-09"),
    Rule("refund", writes=True, max_spend=100.0, owner="bruno",
         assumption="refunds up to 100 per run, within the return window", approved_on="2026-12-09"),
]


def human_approves(action):
    # In real use this asks a person. Here: the person approves emails and small refunds only.
    return action["tool"] in ("send_email", "refund")


Path("demo_decisions.jsonl").unlink(missing_ok=True)
gate = Gate(RULES, log_path="demo_decisions.jsonl", approver=human_approves)

ACTIONS = [
    {"tool": "read_file", "args": {"path": "notes.txt"}},
    {"tool": "send_email", "args": {"to": "customer@example.com"}},
    {"tool": "refund", "cost": 60},
    {"tool": "refund", "cost": 60},          # would pass the spend cap
    {"tool": "delete_database"},             # no rule: default deny
    {"tool": "send_email", "args": {"to": "other@example.com"}},
]

for a in ACTIONS:
    d = gate.check(a)
    print(f"{d.status:<15} {a['tool']:<16} {d.reason}")

# Now try to rewrite history: turn the blocked delete into an allowed one.
log = Path("demo_decisions.jsonl")
print("\nlog intact:     ", verify_log(str(log)))
rows = log.read_text(encoding="utf-8").splitlines()
rows[4] = rows[4].replace('"blocked"', '"allowed"')
log.write_text("\n".join(rows) + "\n", encoding="utf-8")
print("after tampering:", verify_log(str(log)))
