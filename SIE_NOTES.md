# Update 2026-12-07: SIE is now used directly

The first version of this project (below) ran on the open-source
`superlinked` framework because no SIE SDK could be found on 2026-12-04.
That finding was wrong or out of date: `sie-sdk` and `sie-server` are on
PyPI (Python 3.12) and `sie-server serve` runs locally on CPU. The agent
now calls SIE for embeddings (`encode`) and reranking (`score`) through
`triage_agent/sie_backend.py`, selected with `TRIAGE_BACKEND=sie`. The
framework backend is kept as a fallback. Everything below describes the
earlier framework-only version.

---

# SIE reality check (performed 2026-12-04, before building)

## What was checked

- PyPI package index for the Superlinked family:
  - `superlinked` exists (37.5.2 at check time, `requires_python >=3.10,<3.13`).
    This is the open-source Superlinked **framework**: schemas, vector spaces,
    indexes, in-memory executor, queries.
  - `superlinked-server` exists (1.56.5 at check time): the self-hostable
    vector database server (REST executor target).
  - `superlinked-inference-engine`, `superlinked-inference`, and `sie` all
    return **404** on PyPI. There is no publicly installable Python SDK under
    those names.
- Superlinked's current product pages describe the **Superlinked Inference
  Engine (SIE)** as a hosted/managed inference service. No public local SDK,
  local server image, or MCP server for SIE was found that can be installed
  and run in this offline sandbox.

## Decision taken

The hosted SIE is **not** publicly installable locally, so this project does
**not** claim to call SIE. Instead it is built on the open-source
`superlinked` framework, run locally and fully in-memory, using the same
building blocks SIE exposes as capabilities:

| SIE capability (per problem statement) | What this project actually runs |
| --- | --- |
| embeddings | `TextSimilaritySpace` backed by the local sentence-transformers model `all-MiniLM-L6-v2`, via the framework's in-memory executor |
| reranking | A second, weighted multi-space query: text similarity space + `CategoricalSimilaritySpace` over the runbook `service` field. The categorical space re-ranks candidates toward runbooks for the alerting service. The eval compares this against the text-only query. |
| classify | A second framework index of labeled severity exemplars; the alert text is matched against exemplars with the same text similarity space and the nearest exemplar's severity label is used (nearest-neighbour classification over embeddings) |
| guard | Implemented in the agent itself (`triage_agent/guardrails.py`) as deterministic policy checks, not a Superlinked component. Stated plainly: this part is ours, not Superlinked's. |

## Honesty notes

- No Superlinked cloud account, API key, or hosted endpoint is used.
- The framework, the embedding model, and all data run locally and offline.
- If a hosted SIE endpoint becomes available, `triage_agent/retrieval.py`
  is the single integration point that would change; the agent, guardrails,
  checks, and eval harness would not.

## Versions actually run (measured 2026-12-04)

- `superlinked` 37.5.2, `sentence-transformers` 5.7.0, `torch` 2.15.0,
  Python 3.12.3, pytest 8.x.
- Embedding model: `sentence-transformers/all-MiniLM-L6-v2` (~90 MB,
  downloaded from Hugging Face on first run).

## Compatibility shim (one line in `triage_agent/retrieval.py`)

superlinked 37.5.2's sentence-transformers engine reads
`SentenceTransformer._model_config`, an attribute that
sentence-transformers 5.7.0 renamed to the `_get_model_config()` method.
Without a shim, the first embedding call raises
`AttributeError: 'SentenceTransformer' object has no attribute
'_model_config'`. The project adds a class-level property that restores
the old attribute name and delegates to `_get_model_config()`; it changes
no embedding behaviour and is the only place the project patches a
library. (Downgrading sentence-transformers was not chosen because
superlinked 37.5.2 pins `sentence-transformers >=5.0.0,<6.0.0` and the
shim is smaller and fully local.)
