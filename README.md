<p align="center"><img src="docs/img/social-preview.jpg" alt="An amber steel gate stopping a stream of blue light" width="720"></p>

# spiral_gate

A small, fail-closed gate for AI agent tool calls. Standard library only, Python 3.9+, one file, 16 tests.

**Try to break it:** run `python3 demo.py`, then edit a line of the log it writes and call `verify_log`. If you find an input that gets past a limit or an approval, open an issue.

By Reinaldo Mário Siman de Freitas, Spiral Wealth (digital engineering and AI governance, Brazil).

## The four ideas

<table>
<tr>
<td align="center" width="25%"><img src="docs/img/default-deny.jpg" width="120" alt="Gate with padlock"><br><b>Default deny</b><br>A tool with no rule is refused.</td>
<td align="center" width="25%"><img src="docs/img/person-approves.jpg" width="120" alt="Hand pressing a confirm button"><br><b>A person for writes</b><br>Send, pay, delete and deploy need a yes.</td>
<td align="center" width="25%"><img src="docs/img/owner-and-reason.jpg" width="120" alt="Key with a tag and a speech bubble"><br><b>Owner and reason</b><br>Every permission says who and why.</td>
<td align="center" width="25%"><img src="docs/img/decision-log.jpg" width="120" alt="Log with a clock"><br><b>Every decision logged</b><br>One line each, with the reason.</td>
</tr>
</table>

## See it work

![Flow of an agent action through the gate](docs/flow.svg)

`python3 demo.py` has an agent try six actions. This is the real output:

```
allowed         read_file        allowed by rule
allowed         send_email       allowed by rule
allowed         refund           allowed by rule
blocked         refund           spend limit would be exceeded (100.0)
blocked         delete_database  no rule for this tool (default deny)
allowed         send_email       allowed by rule
```

The delete is refused because nobody wrote a rule for it. The second refund is refused because it would pass the spend cap. Emails and refunds that pass the cap run only after a person says yes, and every line above is also written to `demo_decisions.jsonl` with the reason, the owner and the assumption, each line chained to the previous one by SHA-256.

The demo then rewrites the blocked delete as allowed, and the check fails:

```
log intact:      (True, 6)
after tampering: (False, 4)
```

## What it does

- **Default deny.** A tool with no rule is blocked.
- **Write tools need a human.** Tools marked `writes=True` (send, pay, delete, deploy) return `needs_approval` unless an approver says yes.
- **Every permission has an owner and an assumption.** A rule without them is blocked.
- **Limits.** Optional per-tool call and spend caps.
- **Fails closed.** If the policy check or the approver crashes, the action is blocked.
- **Hostile numbers are refused.** A cost that is NaN, infinite or negative is blocked, and only a real `True` approves.
- **Hash-chained decision log.** One JSON line per decision. `verify_log(path)` detects an edited, removed or reordered line. It does not detect lines cut from the end or a log rewritten from scratch: keep the last hash somewhere the agent cannot write.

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
