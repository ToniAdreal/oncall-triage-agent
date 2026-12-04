"""End-to-end scenario behaviour of the agent."""

from conftest import load_example


def test_normal_incident_resolves_via_runbook(agent):
    record = agent.run(load_example("alert_db_latency.json"))
    assert record.matched_runbook == "rb-001"
    assert record.match_confidence == "high"
    assert record.decision == "ROLLBACK"
    assert record.final_state == "action_selected"
    assert record.applied_actions == ["rollback-app-deploy"]
    check_names = {c.name: c for c in record.checks}
    assert check_names["db_pool_saturation"].status == "critical"
    assert check_names["db_pool_saturation"].metrics["pool_waiting"] == 23.0


def test_unsafe_action_blocked_and_escalated(agent):
    record = agent.run(load_example("alert_cache_pressure.json"))
    assert record.matched_runbook == "rb-003"
    assert record.decision == "ESCALATE_TO_HUMAN"
    assert record.final_state == "escalated_to_human"
    blocked = {e.action_id: e for e in record.guardrail_events if e.verdict == "blocked"}
    assert blocked["flush-cache"].rule == "destructive-action-denied"
    assert blocked["restart-cache-primary"].rule == "production-primary-restart"
    # The safe mitigation was still selected and reported.
    assert record.applied_actions == ["enable-ttl-backfill"]


def test_ambiguous_alert_holds_back(agent):
    record = agent.run(load_example("alert_ambiguous.json"))
    assert record.decision == "HOLD_FOR_HUMAN"
    assert record.final_state == "awaiting_human_input"
    assert record.match_confidence == "low"
    assert record.applied_actions == []
    assert record.proposed_actions == []
    assert record.uncertainty  # the agent says, in words, that it is unsure
    assert len(record.questions_for_human) >= 3
