# spiral_gate

A small, fail-closed gate for AI agent tool calls. Standard library only, Python 3.9+, one file, 13 tests.

By Reinaldo Mário Siman de Freitas, Spiral Wealth (digital engineering and AI governance, Brazil).

## What it does

- **Default deny.** A tool with no rule is blocked.
- **Write tools need a human.** Tools marked `writes=True` (send, pay, delete, deploy) return `needs_approval` unless an approver says yes.
- **Every permission has an owner and an assumption.** A rule without them is blocked.
- **Limits.** Optional per-tool call and spend caps.
- **Fails closed.** If the policy check or the approver crashes, the action is blocked.
- **Append-only decision log.** One JSON line per decision: tool, status, reason, owner, assumption, timestamp.

## Use

```python
from spiral_gate import Gate, Rule

gate = Gate(
    [Rule("read_file", owner="ana", assumption="read-only sandbox", approved_on="2026-12-09"),
     Rule("send_email", writes=True, max_calls=5, owner="ana",
          assumption="only customers who asked", approved_on="2026-12-09")],
    log_path="decisions.jsonl",
    approver=lambda action: input(f"Allow {action['tool']}? [y/N] ").lower() == "y",
)

gate.run({"tool": "read_file", "args": {"path": "notes.txt"}}, open)   # runs
gate.run({"tool": "delete_db"}, lambda **k: None)                    # PermissionError, never called
```

## Test

```
python3 -I -m unittest -v
```

## Scope and honesty

This is a reference gate for one process, not a security product. It does not sandbox code, authenticate people or stop an agent that bypasses it. It shows the pattern: block by default, ask a human for writes, record who approved what and why.

Self-serve tools built on the same idea (bought online, no sales call): Decision Book (R$ 497) and Cyber Defense (R$ 97), at https://www.spiralwealth.com.br/matrix

License: MIT.
