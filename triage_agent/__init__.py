"""On-call triage agent built for Infer-a-Thon (Geek Room x Superlinked).

Pipeline: alert (trigger) -> Superlinked retrieval + reranking over the
runbook corpus -> severity classification -> read-only diagnostic checks
-> deterministic planner -> guardrail policy -> structured JSON record
plus a human handoff summary (the artefact).
"""

__all__ = ["__version__"]

__version__ = "0.1.0"
