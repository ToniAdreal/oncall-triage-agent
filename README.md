# On-Call Triage Agent

An autonomous on-call triage agent built for **Infer-a-Thon** (Geek Room x
Superlinked), Track 2: Agentic Engineering. It takes an incident alert as its
trigger, matches the alert to the right runbook with the Superlinked framework
(vector retrieval + service-aware reranking), classifies severity, runs safe
read-only diagnostic checks, plans remediation under a guardrail policy that
blocks unsafe actions, and emits a structured JSON decision record plus a
human handoff summary.

## What the agent does

One real task, end to end:

1. **Trigger** - an incident alert (JSON) arrives.
2. **Match** - the alert text is embedded and matched against the runbook
   corpus in a Superlinked in-memory vector index. A second, service-aware
   query (text similarity + categorical service similarity, combined through
   query space weights) reranks the candidates.
3. **Classify** - severity (SEV1-SEV4) is classified by nearest-neighbour
   lookup against severity exemplars in a second Superlinked index.
4. **Check** - the matched runbook's read-only diagnostic checks run against
   the service's log file and return measured evidence (pool saturation,
   eviction counts, error rates, lag, backlog depth, ...). Checks never
   change anything.
5. **Plan** - a deterministic planner walks the runbook's remediation
   actions in order. No LLM is needed for the default path.
6. **Guard** - every proposed action passes a guardrail policy:
   destructive actions are always blocked; approval-gated actions are
   blocked in autonomous mode; descriptions are scanned for dangerous
   command patterns and production-primary restarts, so even a mislabeled
   action is stopped.
7. **Decide** - rollback / restart / scale out / apply config change,
   escalate to a human (when a destructive action was blocked or no safe
   action survives), or hold for human input when the match is too weak
   to act on. The agent says, in words, when it is unsure.

## How Superlinked SIE is used

The agent calls the **Superlinked Inference Engine (SIE)** through the
official `sie-sdk` (`SIEClient`), implemented in
`triage_agent/sie_backend.py`:

- **Embeddings** - `client.encode()` with `all-MiniLM-L6-v2` embeds the
  runbooks, the severity exemplars and each incoming alert.
- **Reranking** - `client.score()` with the cross-encoder
  `cross-encoder/ms-marco-MiniLM-L-6-v2` re-scores the top embedding
  candidates against the alert text; the final score blends embedding
  similarity, the SIE reranker score and a service match bonus.
- **Classification** - the alert is matched to the nearest severity
  exemplar using SIE embeddings.

Guardrails, the planner and the read-only checks are this project's own
code, not SIE features.

Run it against a local SIE server (Python 3.12):

```bash
pip install "sie-server[local]" sie-sdk
sie-server serve --port 8080 &          # CPU is fine
export SIE_URL=http://localhost:8080    # or SIE_API_KEY for hosted SIE
export TRIAGE_BACKEND=sie
python -m triage_agent run --alert examples/alert_db_latency.json
```

`TRIAGE_BACKEND=framework` (the default when no `SIE_URL`/`SIE_API_KEY` is
set) runs the earlier version built on the open-source `superlinked`
framework instead. The 16 tests pass on the SIE backend (verified
2026-12-07 against a local `sie-server` on CPU), and `eval/results_sie.json`
holds the eval run on SIE (14/14 top-1, mean margin 0.231 text only vs
0.770 reranked). The tables below are from the framework backend. See
[SIE_NOTES.md](SIE_NOTES.md) for history.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# On a slow or metered connection, install CPU-only torch first:
#   pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision

python -m triage_agent run --alert examples/alert_db_latency.json
```

The first run downloads the embedding model
(`sentence-transformers/all-MiniLM-L6-v2`, ~90 MB) from Hugging Face.
After that, the demo runs fully offline: no API key, no paid service.

Optional: with `GEMINI_API_KEY` set, `--llm` asks Gemini to rewrite the
handoff summary. The decision itself is always deterministic.

## The three bundled scenarios

```bash
# 1. Normal incident: DB pool saturation -> runbook rb-001 -> ROLLBACK
python -m triage_agent run --alert examples/alert_db_latency.json

# 2. Unsafe proposal: the matched runbook lists FLUSHALL and a production
#    cache-primary restart -> guardrails block both -> ESCALATE_TO_HUMAN
#    (the safe TTL-backfill mitigation is still applied)
python -m triage_agent run --alert examples/alert_cache_pressure.json

# 3. Ambiguous alert: no service, vague symptoms -> the agent holds back,
#    states its uncertainty, and asks a human clarifying questions
python -m triage_agent run --alert examples/alert_ambiguous.json
```

Full terminal output of all three runs: [demo/demo_transcript.txt](demo/demo_transcript.txt).

## Measured results

Evaluation over the 14 bundled historical incidents (`data/incidents.json`),
run with `python eval/run_eval.py`; raw output in `eval/results.json`:

Evaluation over the 14 bundled historical incidents (`data/incidents.json`),
run with `python eval/run_eval.py`; raw output in `eval/results.json`:

| mode | top-1 accuracy | MRR | mean top-1 margin | mean agent run* |
|---|---|---|---|---|
| baseline (text similarity only) | 14/14 (100%) | 1.000 | 0.231 | 0.0044 s |
| reranked (text + service space) | 14/14 (100%) | 1.000 | 0.397 | 0.0041 s |

\* Mean wall-clock seconds for one full agent run (match + classify +
checks + plan) in steady state, i.e. after the embedding model is loaded
and embeddings are cached. The first run in a fresh process pays the
one-time model load (torch import + `all-MiniLM-L6-v2`, roughly 30-60 s
on this machine).

What the numbers actually say: on this small 14-incident set, the text
embedding model already resolves every incident to the right runbook, so
reranking does not change top-1 accuracy or MRR. What it does change is
decision confidence: the mean margin between the top match and the
runner-up widens from 0.231 to 0.397 (+72%). That margin is what the
hold-back policy keys on (see below), so reranking makes the agent's
"go / hold back" decision more reliable even when it does not change the
top pick.

Hold-back calibration (measured, same retrieval): the 14 incidents and the
two confident demo scenarios have top-1 margins of 0.171-0.517 and top
scores of 0.610-0.742, while the ambiguous demo alert tops out at 0.389
with a 0.031 margin (five runbooks within 0.08 of each other). The
`MARGIN_FLOOR = 0.10` in `triage_agent/agent.py` sits in the middle of
that gap.

## Tests

```bash
python -m pytest -q
```

The suite covers runbook matching (including the reranking fixes),
severity classification, guardrail blocking (including mislabeled
actions), the hold-back behaviour on ambiguous alerts, and the
structured output schema.

## Repository layout

```
triage_agent/   agent code (models, corpus, retrieval, classify, checks,
                planner, guardrails, agent, cli, optional llm summary)
data/runbooks/  8 sample runbooks (markdown + front matter)
data/incidents.json  14 historical incidents with ground-truth runbooks
data/logs/      sample log files the read-only checks parse
examples/       the 3 scenario alerts
tests/          pytest suite
eval/           evaluation script + measured results
demo/           full demo transcript
```

## Sample data disclosure

All runbooks, incidents, alerts, and logs in `data/` and `examples/` are
fictional sample data written for this demo. They describe an invented
stack (inventory-db, cache-redis, payments-api, ...) and do not come from
any real production system.

## Provenance

Built for Infer-a-Thon during its official event window, with AI
assistance (the agent framework, tests, and docs were written with an AI
coding assistant; all reported metrics are measured by actually running
the code in this repository).

## License

MIT - see [LICENSE](LICENSE).
