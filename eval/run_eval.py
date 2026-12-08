"""Measured evaluation: runbook matching with vs without SIE reranking.

For every historical incident in data/incidents.json, the alert text is run
through the Superlinked runbook index twice:

* baseline  - text-similarity space only;
* reranked  - text similarity + categorical service similarity, combined
              by the query's space weights (the reranking step).

We report top-1 accuracy, mean reciprocal rank, and the mean end-to-end
triage time (full agent run: match + classify + checks + plan) in both
modes. All numbers are measured on this machine at run time and written
to eval/results.json. Nothing is hard-coded.

Run:  python eval/run_eval.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from triage_agent.agent import TriageAgent  # noqa: E402
from triage_agent.corpus import load_incidents, load_runbooks  # noqa: E402
from triage_agent.models import Alert  # noqa: E402
from triage_agent.backends import make_classifier, make_retriever  # noqa: E402

DATA_DIR = REPO_ROOT / "data"
from triage_agent.backends import backend_name  # noqa: E402

RESULTS_PATH = REPO_ROOT / "eval" / ("results_sie.json" if backend_name() == "sie" else "results.json")


def evaluate(retriever, incidents, rerank: bool) -> dict:
    top1 = 0
    reciprocal_rank_sum = 0.0
    margin_sum = 0.0
    per_incident = []
    for incident in incidents:
        alert = Alert(
            id=incident["id"],
            title=incident["alert_text"][:60],
            message=incident["alert_text"],
            service=incident["service"],
        )
        matches = retriever.search(alert.text, alert.service, rerank=rerank, limit=5)
        ids = [m.runbook_id for m in matches]
        expected = incident["expected_runbook"]
        rank = ids.index(expected) + 1 if expected in ids else None
        if rank == 1:
            top1 += 1
        reciprocal_rank_sum += (1.0 / rank) if rank else 0.0
        margin = (matches[0].score - matches[1].score) if len(matches) > 1 else matches[0].score
        margin_sum += margin
        per_incident.append(
            {"incident": incident["id"], "expected": expected, "rank": rank, "top1": ids[0] if ids else None}
        )
    n = len(incidents)
    return {
        "top1_accuracy": round(top1 / n, 4),
        "top1_correct": top1,
        "incidents": n,
        "mrr": round(reciprocal_rank_sum / n, 4),
        "mean_top1_margin": round(margin_sum / n, 4),
        "per_incident": per_incident,
    }


def measure_agent_time(agent: TriageAgent, incidents) -> float:
    """Mean wall-clock seconds for one full agent run over the incidents.

    One warm-up pass over all incidents first: the first agent run for a
    given alert text pays one-time costs (embedding-engine warm-up), and
    the classifier's embedding cache is per alert text, so a single
    warm-up incident would leave the other 13 texts cold and make the
    mode measured first look slower for no real reason.
    """
    for incident in incidents:
        alert = Alert(
            id=incident["id"],
            title=incident["alert_text"][:60],
            message=incident["alert_text"],
            service=incident["service"],
            log_file=f"{incident['service']}.log",
        )
        agent.run(alert)
    total = 0.0
    for incident in incidents:
        alert = Alert(
            id=incident["id"],
            title=incident["alert_text"][:60],
            message=incident["alert_text"],
            service=incident["service"],
            log_file=f"{incident['service']}.log",
        )
        start = time.perf_counter()
        agent.run(alert)
        total += time.perf_counter() - start
    return total / len(incidents)


def main() -> int:
    runbooks = load_runbooks(DATA_DIR / "runbooks")
    incidents = load_incidents(DATA_DIR / "incidents.json")
    retriever = make_retriever(runbooks)
    classifier = make_classifier()

    baseline = evaluate(retriever, incidents, rerank=False)
    reranked = evaluate(retriever, incidents, rerank=True)

    agent_baseline = TriageAgent(retriever, classifier, DATA_DIR, rerank=False)
    agent_baseline.register_runbooks(runbooks)
    agent_reranked = TriageAgent(retriever, classifier, DATA_DIR, rerank=True)
    agent_reranked.register_runbooks(runbooks)
    baseline["mean_agent_run_seconds"] = round(measure_agent_time(agent_baseline, incidents), 4)
    reranked["mean_agent_run_seconds"] = round(measure_agent_time(agent_reranked, incidents), 4)

    results = {
        "dataset": f"{len(incidents)} bundled historical incidents (data/incidents.json, fictional sample data)",
        "baseline_text_only": baseline,
        "reranked_with_service_space": reranked,
    }
    RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")

    print(f"Incidents evaluated: {len(incidents)}")
    print(f"{'mode':<28}{'top-1 acc':>10}{'MRR':>8}{'mean margin':>12}{'mean agent run':>16}")
    for label, block in (("baseline (text only)", baseline), ("reranked (+ service)", reranked)):
        print(
            f"{label:<28}{block['top1_accuracy']:>10.2%}{block['mrr']:>8.3f}"
            f"{block['mean_top1_margin']:>12.3f}"
            f"{block['mean_agent_run_seconds']:>15.3f}s"
        )
    print(f"\nFull results written to {RESULTS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
