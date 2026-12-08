"""Backend selection: Superlinked SIE (default when SIE_URL is set) or the
open-source Superlinked framework fallback.

TRIAGE_BACKEND=sie        -> SIEClient (encode + score), needs a running SIE server
TRIAGE_BACKEND=framework  -> in-memory superlinked framework
Default: sie when SIE_URL or SIE_API_KEY is set, otherwise framework.
"""

from __future__ import annotations

import os


def backend_name() -> str:
    choice = os.environ.get("TRIAGE_BACKEND")
    if choice:
        return choice
    return "sie" if (os.environ.get("SIE_URL") or os.environ.get("SIE_API_KEY")) else "framework"


def make_retriever(runbooks):
    if backend_name() == "sie":
        from .sie_backend import SIERunbookRetriever
        return SIERunbookRetriever(runbooks)
    from .retrieval import RunbookRetriever
    return RunbookRetriever(runbooks)


def make_classifier():
    if backend_name() == "sie":
        from .sie_backend import SIESeverityClassifier
        return SIESeverityClassifier()
    from .retrieval import SeverityClassifier
    return SeverityClassifier()
