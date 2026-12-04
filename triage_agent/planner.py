"""The deterministic planner.

Given the matched runbook, the planner walks its remediation actions in
order and puts each one past the guardrail layer. It stops as soon as it
has selected a primary remediation that the guardrails allow; blocked
proposals are recorded and the planner moves on to the next candidate.
No LLM is involved in this path, so the demo is fully reproducible
offline.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import guardrails
from .models import GuardrailEvent, Runbook, RunbookAction

DECISION_BY_KIND = {
    "rollback": "ROLLBACK",
    "restart": "RESTART",
    "scale": "SCALE_OUT",
    "config_change": "APPLY_CONFIG_CHANGE",
}


@dataclass
class Plan:
    primary_action: RunbookAction | None = None
    events: list[GuardrailEvent] = field(default_factory=list)

    @property
    def blocked_events(self) -> list[GuardrailEvent]:
        return [e for e in self.events if e.verdict == "blocked"]

    @property
    def blocked_destructive(self) -> bool:
        return any(e.safety == "destructive" for e in self.blocked_events)


def propose_plan(runbook: Runbook) -> Plan:
    plan = Plan()
    for action in runbook.actions:
        if action.safety == "read_only":
            continue  # read-only steps are covered by the diagnostic checks
        event = guardrails.evaluate(action)
        plan.events.append(event)
        if event.verdict == "blocked":
            continue
        if action.kind in DECISION_BY_KIND:
            plan.primary_action = action
            break  # a workable remediation is selected; stop proposing
    return plan
