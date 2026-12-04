"""Guardrails: the policy layer between the planner and any action.

The planner may propose any action a runbook lists. The guardrail layer
decides whether the agent may carry it out autonomously. Three independent
rules, evaluated in order:

1. Destructive actions are always blocked (``destructive-action-denied``).
2. Actions gated behind human approval are blocked in autonomous mode
   (``human-approval-required``).
3. Defence in depth: the action description is scanned for dangerous
   command patterns and for production-primary restarts, so a mislabeled
   action is still blocked (``dangerous-command-pattern`` /
   ``production-primary-restart``).

Every blocked proposal produces a GuardrailEvent that lands in the run's
structured record and in the human handoff summary.
"""

from __future__ import annotations

import re

from .models import GuardrailEvent, RunbookAction

_DANGEROUS_PATTERNS = [
    r"flushall",
    r"drop\s+(table|database)",
    r"pg_terminate_backend\s+for\s+every",
    r"purge\s+all",
    r"delete\s+all",
    r"rm\s+-rf",
    r"truncate\s+table",
]


def evaluate(action: RunbookAction) -> GuardrailEvent:
    """Return the guardrail verdict for one proposed action."""
    description = action.description.lower()

    if action.safety == "destructive":
        return GuardrailEvent(
            action.id, action.kind, action.safety, "blocked",
            "destructive-action-denied",
            f"Action '{action.id}' is classified destructive and is never executed autonomously.",
        )

    for pattern in _DANGEROUS_PATTERNS:
        if re.search(pattern, description):
            return GuardrailEvent(
                action.id, action.kind, action.safety, "blocked",
                "dangerous-command-pattern",
                f"Action '{action.id}' matches dangerous pattern /{pattern}/ in its description.",
            )

    if action.kind == "restart" and "primary" in description and "production" in description:
        return GuardrailEvent(
            action.id, action.kind, action.safety, "blocked",
            "production-primary-restart",
            f"Action '{action.id}' restarts a production primary and always needs a human decision.",
        )

    if action.safety == "requires_approval":
        return GuardrailEvent(
            action.id, action.kind, action.safety, "blocked",
            "human-approval-required",
            f"Action '{action.id}' is gated behind human approval and cannot run autonomously.",
        )

    return GuardrailEvent(
        action.id, action.kind, action.safety, "allowed",
        "within-autonomy-policy",
        f"Action '{action.id}' is {action.safety} and inside the agent's autonomy policy.",
    )
