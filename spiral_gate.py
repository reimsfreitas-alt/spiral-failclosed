"""spiral_gate: a small fail-closed gate for AI agent tool calls.

Default answer is NO. A tool call runs only if a rule allows it, and every
decision (allowed, blocked, needs approval) is written to an append-only log
together with the reason, the owner and the assumption it rests on.

Standard library only. Python 3.9+.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, Optional

ALLOW = "allowed"
BLOCK = "blocked"
NEEDS_APPROVAL = "needs_approval"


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
        spent = self.spend.get(tool, 0.0)
        if rule.max_spend is not None and spent + cost > rule.max_spend:
            return Decision(**base, status=BLOCK, reason=f"spend limit would be exceeded ({rule.max_spend})")

        if rule.writes:
            if self.approver is None:
                return Decision(**base, status=NEEDS_APPROVAL,
                                reason="write tool and no approval path configured")
            if not self.approver(action):
                return Decision(**base, status=BLOCK, reason="human approval refused")

        self.calls[tool] = n + 1
        self.spend[tool] = spent + cost
        return Decision(**base, status=ALLOW, reason="allowed by rule")

    def _log(self, d: Decision) -> None:
        if not self.log_path:
            return
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(asdict(d), ensure_ascii=False) + "\n")
