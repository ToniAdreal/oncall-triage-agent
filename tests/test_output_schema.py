"""The structured record must carry everything the handoff needs."""

import json

from conftest import load_example

REQUIRED_KEYS = {
    "alert_id",
    "alert_title",
    "service",
    "severity",
    "severity_evidence",
    "matches",
    "matched_runbook",
    "match_confidence",
    "checks",
    "proposed_actions",
    "guardrail_events",
    "applied_actions",
    "decision",
    "final_state",
    "uncertainty",
    "questions_for_human",
    "summary",
    "steps",
}


def test_record_schema_and_json_serialisable(agent):
    record = agent.run(load_example("alert_db_latency.json"))
    data = record.to_dict()
    assert REQUIRED_KEYS <= set(data)
    json.dumps(data)  # must not raise
    assert data["matches"][0]["runbook_id"] == "rb-001"
    assert all("name" in c and "status" in c and "metrics" in c for c in data["checks"])
    assert data["severity"] in {"SEV1", "SEV2", "SEV3", "SEV4"}


def test_steps_show_read_match_check_guard_decide_order(agent):
    record = agent.run(load_example("alert_cache_pressure.json"))
    joined = "\n".join(record.steps)
    order = ["READ", "MATCH", "CLASSIFY", "CONFIDENCE", "CHECK", "GUARD", "DECIDE"]
    positions = [joined.index(token) for token in order]
    assert positions == sorted(positions)
