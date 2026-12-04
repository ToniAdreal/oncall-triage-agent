"""Runbook matching: retrieval quality with and without reranking."""

from triage_agent.models import Alert


def _alert_for(incident) -> Alert:
    return Alert(
        id=incident["id"],
        title=incident["alert_text"][:60],
        message=incident["alert_text"],
        service=incident["service"],
    )


def test_reranked_top1_matches_expected_for_most_incidents(retriever, incidents):
    correct = 0
    for incident in incidents:
        alert = _alert_for(incident)
        matches = retriever.search(alert.text, alert.service, rerank=True, limit=5)
        assert matches, f"no matches for {incident['id']}"
        if matches[0].runbook_id == incident["expected_runbook"]:
            correct += 1
    # The bundled eval set is designed so the reranked query resolves the
    # large majority of historical incidents to the runbook that fixed them.
    assert correct >= 11, f"only {correct}/{len(incidents)} top-1 matches"


def test_reranking_fixes_service_ambiguous_cases(retriever, incidents):
    """Incidents whose text points at the wrong service's runbook must be
    corrected by the service-aware reranked query."""
    tricky = {"inc-009": "rb-003", "inc-011": "rb-008", "inc-013": "rb-005"}
    by_id = {i["id"]: i for i in incidents}
    for incident_id, expected in tricky.items():
        alert = _alert_for(by_id[incident_id])
        matches = retriever.search(alert.text, alert.service, rerank=True, limit=5)
        assert matches[0].runbook_id == expected, (
            f"{incident_id}: expected {expected}, got {matches[0].runbook_id}"
        )


def test_baseline_search_returns_ranked_matches(retriever, incidents):
    alert = _alert_for(incidents[0])
    matches = retriever.search(alert.text, alert.service, rerank=False, limit=5)
    assert len(matches) == 5
    scores = [m.score for m in matches]
    assert scores == sorted(scores, reverse=True)
