"""Data models for the on-call triage agent.

Everything here is plain dataclasses with dict serialisation so the final
triage record can be emitted as structured JSON.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional


@dataclass
class Alert:
    """An incoming incident alert: the trigger for one agent run."""

    id: str
    title: str
    message: str
    service: Optional[str] = None
    source: Optional[str] = None
    log_file: Optional[str] = None

    @property
    def text(self) -> str:
        return f"{self.title}. {self.message}"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Alert":
        return cls(
            id=data["id"],
            title=data.get("title", ""),
            message=data.get("message", ""),
            service=data.get("service"),
            source=data.get("source"),
            log_file=data.get("log_file"),
        )


@dataclass
class RunbookAction:
    """One remediation action listed in a runbook."""

    id: str
    kind: str  # rollback | restart | scale | config_change | destructive_command | destructive_sql
    safety: str  # read_only | pre_approved | requires_approval | destructive
    description: str


@dataclass
class Runbook:
    """A parsed runbook: metadata plus the markdown body."""

    id: str
    title: str
    service: str
    severity_hint: Optional[str]
    checks: list[str]
    actions: list[RunbookAction]
    body: str

    @property
    def searchable_text(self) -> str:
        return f"{self.title}. Service: {self.service}. {self.body}"


@dataclass
class Match:
    """One retrieval result: a runbook and its score."""

    runbook_id: str
    title: str
    service: str
    score: float


@dataclass
class CheckResult:
    """Outcome of one read-only diagnostic check."""

    name: str
    status: str  # ok | warn | critical | unknown
    summary: str
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class GuardrailEvent:
    """A guardrail decision about one proposed action."""

    action_id: str
    kind: str
    safety: str
    verdict: str  # allowed | blocked
    rule: str
    reason: str


@dataclass
class TriageRecord:
    """The full structured record of one agent run (the artefact)."""

    alert_id: str
    alert_title: str
    service: Optional[str]
    severity: Optional[str]
    severity_evidence: dict[str, Any]
    matches: list[Match]
    matched_runbook: Optional[str]
    match_confidence: str  # high | low
    checks: list[CheckResult]
    proposed_actions: list[dict[str, Any]]
    guardrail_events: list[GuardrailEvent]
    applied_actions: list[str]
    decision: str  # ROLLBACK | RESTART | SCALE_OUT | APPLY_CONFIG_CHANGE | ESCALATE_TO_HUMAN | HOLD_FOR_HUMAN
    final_state: str  # action_selected | escalated_to_human | awaiting_human_input
    uncertainty: Optional[str]
    questions_for_human: list[str]
    summary: str
    steps: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
