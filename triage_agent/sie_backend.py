"""Superlinked SIE backend (SIEClient) for retrieval, reranking and severity.

Uses the real Superlinked Inference Engine through ``sie_sdk.SIEClient``:

* ``client.encode``  - dense embeddings (all-MiniLM-L6-v2) for runbooks,
  severity exemplars and the incoming alert.
* ``client.score``   - a cross-encoder reranker (ms-marco-MiniLM-L-6-v2)
  re-scores the top embedding candidates against the alert text.

Point it at a server with ``SIE_URL`` (default ``http://localhost:8080``);
set ``SIE_API_KEY`` for the hosted endpoint. Start a local server with
``pip install "sie-server[local]" && sie-server serve`` (Python 3.12).
Select it with ``TRIAGE_BACKEND=sie``.
"""

from __future__ import annotations

import math
import os

from sie_sdk import SIEClient
from sie_sdk.types import Item

from .models import Match, Runbook
from .exemplars import SEVERITY_EXEMPLARS, SERVICE_WEIGHT

EMBED_MODEL = os.environ.get("SIE_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
RERANK_MODEL = os.environ.get("SIE_RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")


def make_client() -> SIEClient:
    url = os.environ.get("SIE_URL", "http://localhost:8080")
    key = os.environ.get("SIE_API_KEY")
    return SIEClient(url, api_key=key) if key else SIEClient(url)


def _cos(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _dense(result) -> list[float]:
    return [float(x) for x in result["dense"]]


class SIERunbookRetriever:
    """Embeds runbooks with SIE encode, reranks the top hits with SIE score."""

    def __init__(self, runbooks: list[Runbook], client: SIEClient | None = None,
                 service_weight: float = SERVICE_WEIGHT):
        self.client = client or make_client()
        self.runbooks = {rb.id: rb for rb in runbooks}
        self.service_weight = service_weight
        ids = list(self.runbooks)
        results = self.client.encode(
            EMBED_MODEL, [Item(text=self.runbooks[i].searchable_text) for i in ids]
        )
        self._vecs = {i: _dense(r) for i, r in zip(ids, results)}

    def search(self, text: str, service: str | None, rerank: bool, limit: int = 5) -> list[Match]:
        q = _dense(self.client.encode(EMBED_MODEL, [Item(text=text)])[0])
        sims = {i: _cos(q, v) for i, v in self._vecs.items()}
        if rerank:
            # Stage 2: SIE cross-encoder scores the top candidates.
            top = sorted(sims, key=sims.get, reverse=True)[: max(limit * 2, 6)]
            scored = self.client.score(
                RERANK_MODEL,
                Item(text=text),
                [Item(text=self.runbooks[i].searchable_text) for i in top],
            )
            raw = {}
            for entry in scored["scores"]:
                raw[top[int(str(entry["item_id"]).rsplit("-", 1)[-1])]] = float(entry["score"])
            # squash cross-encoder logits to 0-1 and blend with embedding sim
            final = {}
            for i in top:
                ce = 1.0 / (1.0 + math.exp(-raw.get(i, 0.0)))
                bonus = self.service_weight if service and self.runbooks[i].service == service else 0.0
                final[i] = (sims[i] + ce) / 2.0 + bonus
        else:
            final = sims
        ranked = sorted(final, key=final.get, reverse=True)[:limit]
        return [
            Match(
                runbook_id=i,
                title=self.runbooks[i].title,
                service=self.runbooks[i].service,
                score=float(final[i]),
            )
            for i in ranked
        ]


class SIESeverityClassifier:
    """Nearest-exemplar severity using SIE embeddings."""

    def __init__(self, client: SIEClient | None = None):
        self.client = client or make_client()
        results = self.client.encode(EMBED_MODEL, [Item(text=e["text"]) for e in SEVERITY_EXEMPLARS])
        self._vecs = [_dense(r) for r in results]

    def classify(self, text: str) -> tuple[str, dict]:
        q = _dense(self.client.encode(EMBED_MODEL, [Item(text=text)])[0])
        scores = [_cos(q, v) for v in self._vecs]
        best = max(range(len(scores)), key=scores.__getitem__)
        ex = SEVERITY_EXEMPLARS[best]
        return ex["severity"], {
            "top_exemplar_id": ex["id"],
            "top_exemplar_severity": ex["severity"],
            "score": round(scores[best], 4),
        }
