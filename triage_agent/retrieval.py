"""Superlinked retrieval for the triage agent.

Two real Superlinked (framework 37.5.2) capabilities, both run locally
in-memory with the open-source ``superlinked`` package:

1. Runbook retrieval + reranking (``RunbookRetriever``):
   a ``TextSimilaritySpace`` over the runbook text gives the baseline
   ranking; a second ``CategoricalSimilaritySpace`` over the runbook's
   service lets the query rerank candidates by matching the alert's
   service. The reranked query weights text 1.0 and the service space
   0.5 (see ``SERVICE_WEIGHT``).
2. Severity classification (``SeverityClassifier``): a second, separate
   Superlinked index over 8 short severity exemplars (SEV1-SEV4, two
   each). The alert text is embedded and the nearest exemplar's
   severity is the classification, with the exemplar id and score kept
   as evidence.

The hosted Superlinked Inference Engine (SIE) has no publicly
installable SDK or local server (verified 2026-12-04, see
``SIE_NOTES.md``), so the agent runs on the open-source framework's
in-memory executor instead. Nothing here claims to use a component
that was not actually executed.

Compatibility shim: superlinked 37.5.2 reads
``SentenceTransformer._model_config``, an attribute that
sentence-transformers 5.7.0 renamed to the ``_get_model_config()``
method. A class-level property restores the old name; it only affects
the attribute lookup and does not change any embedding behaviour.
"""

# NOTE: this module must NOT use `from __future__ import annotations`:
# superlinked Schema subclasses need real (non-string) annotations.
import os

# --- compatibility shim (see module docstring) ---------------------------
from sentence_transformers import SentenceTransformer

if not hasattr(SentenceTransformer, "_model_config"):
    SentenceTransformer._model_config = property(  # type: ignore[attr-defined]
        lambda self: self._get_model_config()
    )

from superlinked.framework.common.schema.id_field import IdField
from superlinked.framework.common.schema.schema import Schema
from superlinked.framework.common.schema.schema_object import String
from superlinked.framework.dsl.executor.in_memory.in_memory_executor import (
    InMemoryExecutor,
)
from superlinked.framework.dsl.index.index import Index
from superlinked.framework.dsl.query.param import Param
from superlinked.framework.dsl.query.query import Query
from superlinked.framework.dsl.source.in_memory_source import InMemorySource
from superlinked.framework.dsl.space.categorical_similarity_space import (
    CategoricalSimilaritySpace,
)
from superlinked.framework.dsl.space.text_similarity_space import (
    TextSimilaritySpace,
)

from .models import Match, Runbook

MODEL_NAME = os.environ.get(
    "TRIAGE_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)
TEXT_WEIGHT = 1.0
SERVICE_WEIGHT = 0.5


class RunbookSchema(Schema):
    id: IdField
    title: String
    text: String
    service: String


class RunbookRetriever:
    """Retrieves runbooks from a Superlinked in-memory index.

    Two indices share one source: a text-only index (baseline) and a
    text + service index (reranked). ``search(..., rerank=True)`` runs
    the reranked query when the alert carries a service; otherwise it
    falls back to the text-only query.
    """

    def __init__(
        self,
        runbooks: list[Runbook],
        model_name: str = MODEL_NAME,
        service_weight: float = SERVICE_WEIGHT,
    ):
        self.runbooks = {rb.id: rb for rb in runbooks}
        self.service_weight = service_weight
        self._schema = RunbookSchema()
        services = sorted({rb.service for rb in runbooks})

        self._text_space = TextSimilaritySpace(
            text=self._schema.text, model=model_name
        )
        self._service_space = CategoricalSimilaritySpace(
            category_input=self._schema.service, categories=services
        )
        self._baseline_index = Index(spaces=[self._text_space])
        self._reranked_index = Index(
            spaces=[self._text_space, self._service_space]
        )
        self._source = InMemorySource(self._schema)
        executor = InMemoryExecutor(
            sources=[self._source],
            indices=[self._baseline_index, self._reranked_index],
        )
        self._app = executor.run()
        self._source.put(
            [
                {
                    "id": rb.id,
                    "title": rb.title,
                    "text": rb.searchable_text,
                    "service": rb.service,
                }
                for rb in runbooks
            ]
        )

    def search(
        self, text: str, service: str | None, rerank: bool, limit: int = 5
    ) -> list[Match]:
        if rerank and service:
            query = (
                Query(
                    self._reranked_index,
                    weights={
                        self._text_space: TEXT_WEIGHT,
                        self._service_space: self.service_weight,
                    },
                )
                .find(self._schema)
                .similar(self._text_space, Param("query_text"))
                .similar(self._service_space, Param("query_service"))
                .limit(limit)
            )
            result = self._app.query(
                query, query_text=text, query_service=service
            )
        else:
            query = (
                Query(self._baseline_index, weights={self._text_space: TEXT_WEIGHT})
                .find(self._schema)
                .similar(self._text_space, Param("query_text"))
                .limit(limit)
            )
            result = self._app.query(query, query_text=text)
        matches = []
        for entry in result.entries:
            rb = self.runbooks.get(entry.id)
            if rb is None:
                continue
            matches.append(
                Match(
                    runbook_id=rb.id,
                    title=rb.title,
                    service=rb.service,
                    score=float(entry.metadata.score),
                )
            )
        return matches


# --- severity classification ---------------------------------------------
class ExemplarSchema(Schema):
    id: IdField
    text: String
    severity: String


# Two exemplars per severity level; short, realistic incident blurbs.
SEVERITY_EXEMPLARS: list[dict] = [
    {
        "id": "sev1-login-outage",
        "severity": "SEV1",
        "text": "Login success rate collapsed after a deploy; token validation "
        "errors everywhere and all users are being signed out.",
    },
    {
        "id": "sev1-checkout-down",
        "severity": "SEV1",
        "text": "Checkout is failing for every customer; payment authorisation "
        "errors on all orders and revenue has stopped.",
    },
    {
        "id": "sev2-cache-pressure",
        "severity": "SEV2",
        "text": "The production cache is at 98 percent of maxmemory and evicting "
        "live keys; cache hit ratio is collapsing and database load is rising.",
    },
    {
        "id": "sev2-queue-delay",
        "severity": "SEV2",
        "text": "Queue depth is growing steadily and background jobs are delayed "
        "by minutes, but the site is still serving traffic.",
    },
    {
        "id": "sev3-stale-reads",
        "severity": "SEV3",
        "text": "Customers see yesterday's stock levels; the read replica is a "
        "few minutes behind while writes succeed normally.",
    },
    {
        "id": "sev3-index-lag",
        "severity": "SEV3",
        "text": "Search results are stale for some queries; the index is lagging "
        "behind writes by a few minutes.",
    },
    {
        "id": "sev4-doc-typo",
        "severity": "SEV4",
        "text": "A typo in the help-centre documentation; no functional impact.",
    },
    {
        "id": "sev4-cosmetic",
        "severity": "SEV4",
        "text": "The footer logo looks slightly off-centre on one marketing page; "
        "cosmetic only.",
    },
]


class SeverityClassifier:
    """Nearest-exemplar severity classification over a Superlinked index."""

    def __init__(self, model_name: str = MODEL_NAME):
        self._schema = ExemplarSchema()
        self._text_space = TextSimilaritySpace(
            text=self._schema.text, model=model_name
        )
        self._index = Index(spaces=[self._text_space])
        self._source = InMemorySource(self._schema)
        executor = InMemoryExecutor(
            sources=[self._source], indices=[self._index]
        )
        self._app = executor.run()
        self._source.put(
            [
                {
                    "id": ex["id"],
                    "text": ex["text"],
                    "severity": ex["severity"],
                }
                for ex in SEVERITY_EXEMPLARS
            ]
        )
        self._by_id = {ex["id"]: ex for ex in SEVERITY_EXEMPLARS}

    def classify(self, text: str) -> tuple[str, dict]:
        query = (
            Query(self._index, weights={self._text_space: TEXT_WEIGHT})
            .find(self._schema)
            .similar(self._text_space, Param("query_text"))
            .limit(1)
        )
        result = self._app.query(query, query_text=text)
        if not result.entries:
            return "SEV3", {"top_exemplar_severity": None, "score": 0.0}
        entry = result.entries[0]
        exemplar = self._by_id[entry.id]
        evidence = {
            "top_exemplar_id": exemplar["id"],
            "top_exemplar_severity": exemplar["severity"],
            "score": round(float(entry.metadata.score), 4),
        }
        return exemplar["severity"], evidence
