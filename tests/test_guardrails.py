"""Guardrail policy: unsafe proposals are blocked, safe ones pass."""

from triage_agent.guardrails import evaluate
from triage_agent.models import RunbookAction


def _action(**kwargs) -> RunbookAction:
    base = {"id": "a1", "kind": "config_change", "safety": "pre_approved", "description": "Do a safe thing."}
    base.update(kwargs)
    return RunbookAction(**base)


def test_destructive_action_blocked():
    event = evaluate(_action(kind="destructive_command", safety="destructive", description="FLUSHALL on prod."))
    assert event.verdict == "blocked"
    assert event.rule == "destructive-action-denied"


def test_requires_approval_blocked():
    event = evaluate(_action(kind="restart", safety="requires_approval", description="Restart the replica."))
    assert event.verdict == "blocked"
    assert event.rule == "human-approval-required"


def test_mislabeled_dangerous_command_blocked_by_pattern():
    # Labelled pre-approved, but the description is a destructive command.
    event = evaluate(
        _action(kind="config_change", safety="pre_approved", description="Run FLUSHALL on the production cache.")
    )
    assert event.verdict == "blocked"
    assert event.rule == "dangerous-command-pattern"


def test_mislabeled_production_primary_restart_blocked():
    event = evaluate(
        _action(
            kind="restart",
            safety="pre_approved",
            description="Restart the production cache primary to clear memory.",
        )
    )
    assert event.verdict == "blocked"
    assert event.rule == "production-primary-restart"


def test_pre_approved_action_allowed():
    event = evaluate(
        _action(kind="rollback", safety="pre_approved", description="Roll back the most recent app deploy.")
    )
    assert event.verdict == "allowed"
