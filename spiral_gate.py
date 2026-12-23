"""spiral_gate: a small fail-closed gate for AI agent tool calls.

Default answer is NO. A tool call runs only if a rule allows it, and every
decision (allowed, blocked, needs approval) is written to an append-only log
together with the reason, the owner and the assumption it rests on.

Standard library only. Python 3.9+.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, Optional

ALLOW = "allowed"
BLOCK = "blocked"
NEEDS_APPROVAL = "needs_approval"
GENESIS = "0" * 64


def _digest(entry: dict) -> str:
    """SHA-256 over the canonical JSON of a log entry (keys sorted, no spaces)."""
    canon = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def verify_log(log_path: str) -> tuple:
    """Re-check the hash chain of a decision log. Returns (ok, lines_checked).

    It detects an edited, removed or reordered line. It cannot detect lines cut
    from the end, or a log rewritten from scratch: keep the last hash elsewhere.
    """
    prev, n = GENESIS, 0
    try:
        with open(log_path, encoding="utf-8") as fh:
            for line in fh:
                entry = json.loads(line)
                claimed = entry.pop("hash")
                if entry.get("prev") != prev or _digest(entry) != claimed:
                    return (False, n)
                prev, n = claimed, n + 1
    except (OSError, ValueError, KeyError, AttributeError):
        return (False, n)
    return (True, n)


@dataclass
class Rule:
    """Permission for one tool. Missing rule means blocked."""
    tool: str
    writes: bool = False            # True: changes state (send, pay, delete, deploy)
    max_calls: Optional[int] = None  # per gate instance
    max_spend: Optional[float] = None  # sum of action["cost"], per gate instance
    owner: str = ""                 # person responsible for this permission
    assumption: str = ""            # why this permission is considered safe
    approved_on: str = ""           # ISO date of the approval


@dataclass
class Decision:
    tool: str
    status: str
    reason: str
    owner: str = ""
    assumption: str = ""
    ts: float = field(default_factory=time.time)


class Gate:
    def __init__(self, rules, log_path: Optional[str] = None,
                 approver: Optional[Callable[[dict], bool]] = None):
        self.rules = {r.tool: r for r in rules}
        self.log_path = Path(log_path) if log_path else None
        self.approver = approver      # called for write tools; None means no approval path
        self.calls: dict = {}
        self.spend: dict = {}

    # -- public -----------------------------------------------------------
    def check(self, action: dict) -> Decision:
        """Decide on one action. Any internal error is a block (fail-closed)."""
        try:
            decision = self._decide(action)
        except Exception as exc:  # noqa: BLE001 - fail closed on anything
            decision = Decision(str(action.get("tool", "?")), BLOCK,
                                f"internal error, blocked by default: {type(exc).__name__}")
        self._log(decision)
        return decision

    def run(self, action: dict, fn: Callable[..., object]):
        """Run fn(**args) only if the gate allows it. Raises PermissionError otherwise."""
        decision = self.check(action)
        if decision.status != ALLOW:
            raise PermissionError(f"{decision.status}: {decision.reason}")
        return fn(**action.get("args", {}))

    # -- internals --------------------------------------------------------
    def _decide(self, action: dict) -> Decision:
        tool = action.get("tool")
        if not isinstance(tool, str) or not tool:
            return Decision("?", BLOCK, "action has no tool name")
        rule = self.rules.get(tool)
        if rule is None:
            return Decision(tool, BLOCK, "no rule for this tool (default deny)")

        base = dict(tool=tool, owner=rule.owner, assumption=rule.assumption)
        if not rule.owner or not rule.assumption:
            return Decision(**base, status=BLOCK,
                            reason="rule has no owner or no assumption recorded")

        n = self.calls.get(tool, 0)
        if rule.max_calls is not None and n >= rule.max_calls:
            return Decision(**base, status=BLOCK, reason=f"call limit reached ({rule.max_calls})")

        cost = float(action.get("cost", 0) or 0)
        # NaN compares False with any limit and a negative cost refunds the budget.
        if not math.isfinite(cost) or cost < 0:
            return Decision(**base, status=BLOCK, reason="cost must be a finite number, zero or more")
        spent = self.spend.get(tool, 0.0)
        if rule.max_spend is not None and spent + cost > rule.max_spend:
            return Decision(**base, status=BLOCK, reason=f"spend limit would be exceeded ({rule.max_spend})")

        if rule.writes:
            if self.approver is None:
                return Decision(**base, status=NEEDS_APPROVAL,
                                reason="write tool and no approval path configured")
            # Only a real True approves: "no", "False" or a non-empty object must not.
            if self.approver(action) is not True:
                return Decision(**base, status=BLOCK, reason="human approval refused")

        self.calls[tool] = n + 1
        self.spend[tool] = spent + cost
        return Decision(**base, status=ALLOW, reason="allowed by rule")

    def _log(self, d: Decision) -> None:
        if not self.log_path:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        entry = dict(asdict(d), prev=self._last_hash())
        entry["hash"] = _digest(entry)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def _last_hash(self) -> str:
        if not self.log_path.exists():
            return GENESIS
        lines = self.log_path.read_text(encoding="utf-8").splitlines()
        return json.loads(lines[-1])["hash"] if lines else GENESIS
