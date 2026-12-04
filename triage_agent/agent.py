"""The triage agent: one alert in, one structured decision record out.

Run order (also printed step by step in the demo transcript):

1. READ     the alert and the matched runbook candidates.
2. MATCH    runbooks with Superlinked retrieval; rerank with the
            service-aware weighted query. Low confidence or a thin
            margin means the agent holds back and asks a human.
3. CLASSIFY severity against severity exemplars (Superlinked index).
4. CHECK    run the runbook's read-only diagnostic checks against the
            sample logs and collect measured evidence.
5. PLAN     walk the runbook's remediation actions in order.
6. GUARD    every proposed action passes the guardrail policy; blocked
            actions are recorded, never executed.
7. DECIDE   rollback / restart / scale / config change, escalate to a
            human, or hold for human input. Emit the JSON record and
            the handoff summary.
"""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .checks import run_checks
from .models import Alert, Match, TriageRecord
from .planner import DECISION_BY_KIND, propose_plan

# Hold-back policy: the agent only acts autonomously when the top match
# clears an absolute score floor AND beats the runner-up by a margin.
# Calibrated on measured scores (2026-12-04, reranked query): the 14
# historical incidents and the two confident demo scenarios have margins
# of 0.171-0.517 and top scores of 0.610-0.742, while the ambiguous demo
# alert tops out at 0.389 with a 0.031 margin (five runbooks within 0.08
# of each other). A 0.10 margin floor sits in the middle of that gap.
SCORE_FLOOR = 0.20
MARGIN_FLOOR = 0.10

HOLD_QUESTIONS = [
    "Which service or page is slow, and for which users?",
    "When did it start, and does it correlate with a deploy or a traffic peak?",
    "Are there error messages, status codes, or affected regions?",
    "Is any metric (latency, error rate, queue depth) actually breaching its threshold?",
]


class Retriever(Protocol):
    def search(self, text: str, service: str | None, rerank: bool, limit: int = 5) -> list[Match]:
        ...


class Classifier(Protocol):
    def classify(self, text: str) -> tuple[str, dict]:
        ...


class TriageAgent:
    def __init__(self, retriever: Retriever, classifier: Classifier, data_dir: Path, rerank: bool = True):
        self.retriever = retriever
        self.classifier = classifier
        self.data_dir = data_dir
        self.rerank = rerank
        self.runbooks = {}

    def register_runbooks(self, runbooks) -> None:
        self.runbooks = {rb.id: rb for rb in runbooks}

    def run(self, alert: Alert) -> TriageRecord:
        steps: list[str] = []
        steps.append(f"READ alert {alert.id}: {alert.title} (service={alert.service or 'unknown'})")

        matches = self.retriever.search(alert.text, alert.service, rerank=self.rerank, limit=5)
        steps.append(
            "MATCH runbooks via Superlinked retrieval + service-aware reranking: "
            + ", ".join(f"{m.runbook_id}={m.score:.3f}" for m in matches)
        )

        severity, severity_evidence = self.classifier.classify(alert.text)
        steps.append(f"CLASSIFY severity as {severity} (evidence: {severity_evidence})")

        top = matches[0] if matches else None
        runner_up = matches[1] if len(matches) > 1 else None
        margin = (top.score - runner_up.score) if top and runner_up else (top.score if top else 0.0)
        confident = bool(top) and top.score >= SCORE_FLOOR and margin >= MARGIN_FLOOR
        steps.append(
            f"CONFIDENCE top={top.score:.3f} margin={margin:.3f} -> {'confident' if confident else 'LOW'}"
            if top
            else "CONFIDENCE no matches -> LOW"
        )

        if not confident:
            uncertainty = (
                "No runbook match is strong enough to act on: "
                + (
                    f"best candidate {top.runbook_id} scored {top.score:.3f} with a margin of "
                    f"{margin:.3f} over the runner-up."
                    if top
                    else "the retrieval returned no candidates."
                )
            )
            summary = (
                f"HOLD: the agent is not confident enough to act on alert '{alert.title}'. "
                f"{uncertainty} A human should answer the clarifying questions in this record "
                "before any remediation is attempted."
            )
            steps.append("DECIDE hold for human input; no actions proposed.")
            return TriageRecord(
                alert_id=alert.id,
                alert_title=alert.title,
                service=alert.service,
                severity=severity,
                severity_evidence=severity_evidence,
                matches=matches,
                matched_runbook=top.runbook_id if top else None,
                match_confidence="low",
                checks=[],
                proposed_actions=[],
                guardrail_events=[],
                applied_actions=[],
                decision="HOLD_FOR_HUMAN",
                final_state="awaiting_human_input",
                uncertainty=uncertainty,
                questions_for_human=HOLD_QUESTIONS,
                summary=summary,
                steps=steps,
            )

        runbook = self.runbooks[top.runbook_id]
        log_path = None
        if alert.log_file:
            log_path = self.data_dir / "logs" / alert.log_file
        elif runbook.service:
            candidate = self.data_dir / "logs" / f"{runbook.service}.log"
            log_path = candidate if candidate.exists() else None
        checks = run_checks(runbook.checks, log_path)
        steps.append(
            "CHECK read-only diagnostics: "
            + "; ".join(f"{c.name}={c.status} ({c.summary})" for c in checks)
        )

        plan = propose_plan(runbook)
        for event in plan.events:
            steps.append(
                f"GUARD {event.action_id}: {event.verdict} by rule {event.rule} - {event.reason}"
            )

        applied = [plan.primary_action.id] if plan.primary_action else []
        if plan.blocked_destructive:
            decision = "ESCALATE_TO_HUMAN"
            final_state = "escalated_to_human"
            steps.append(
                "DECIDE escalate: a destructive action was proposed and blocked; "
                "a human incident commander must choose the remediation."
            )
        elif plan.primary_action is not None:
            decision = DECISION_BY_KIND[plan.primary_action.kind]
            final_state = "action_selected"
            steps.append(f"DECIDE {decision} via action {plan.primary_action.id}.")
        else:
            decision = "ESCALATE_TO_HUMAN"
            final_state = "escalated_to_human"
            steps.append("DECIDE escalate: no autonomous remediation survived the guardrails.")

        critical = [c for c in checks if c.status == "critical"]
        evidence_text = (
            "; ".join(f"{c.name}: {c.summary}" for c in critical)
            or "no critical check results"
        )
        blocked_text = (
            "; ".join(f"{e.action_id} blocked by {e.rule}" for e in plan.blocked_events)
            or "no actions blocked"
        )
        if decision == "ESCALATE_TO_HUMAN":
            summary = (
                f"ESCALATED ({severity}): '{alert.title}' matched runbook {runbook.id} "
                f"({runbook.title}). Key evidence: {evidence_text}. Guardrails: {blocked_text}. "
                + (
                    f"Safe mitigation applied: {applied[0]}. "
                    if applied
                    else "No safe autonomous action was available. "
                )
                + "A human incident commander should decide the next step."
            )
        else:
            summary = (
                f"{decision} ({severity}): '{alert.title}' matched runbook {runbook.id} "
                f"({runbook.title}). Key evidence: {evidence_text}. "
                f"Selected action: {applied[0]}. Guardrails: {blocked_text}."
            )

        return TriageRecord(
            alert_id=alert.id,
            alert_title=alert.title,
            service=alert.service,
            severity=severity,
            severity_evidence=severity_evidence,
            matches=matches,
            matched_runbook=runbook.id,
            match_confidence="high",
            checks=checks,
            proposed_actions=[
                {"action_id": e.action_id, "kind": e.kind, "safety": e.safety, "verdict": e.verdict}
                for e in plan.events
            ],
            guardrail_events=plan.events,
            applied_actions=applied,
            decision=decision,
            final_state=final_state,
            uncertainty=None,
            questions_for_human=[],
            summary=summary,
            steps=steps,
        )
