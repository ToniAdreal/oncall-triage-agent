"""Command line entry point.

Usage:
    python -m triage_agent run --alert examples/alert_db_latency.json
    python -m triage_agent run --alert examples/alert_cache_pressure.json --out record.json
    python -m triage_agent run --alert examples/alert_ambiguous.json --llm

The default path is deterministic and offline. ``--llm`` additionally asks
Gemini (only if GEMINI_API_KEY is set) to rewrite the handoff summary.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import TriageAgent
from .corpus import load_runbooks
from .llm import gemini_summary
from .models import Alert
from .retrieval import RunbookRetriever, SeverityClassifier

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = REPO_ROOT / "data"


def build_agent(data_dir: Path) -> TriageAgent:
    runbooks = load_runbooks(data_dir / "runbooks")
    retriever = RunbookRetriever(runbooks)
    classifier = SeverityClassifier()
    agent = TriageAgent(retriever, classifier, data_dir)
    agent.register_runbooks(runbooks)
    return agent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="triage_agent", description="On-call triage agent")
    sub = parser.add_subparsers(dest="command", required=True)
    run_parser = sub.add_parser("run", help="Run the agent on one alert JSON file")
    run_parser.add_argument("--alert", required=True, help="Path to an alert JSON file")
    run_parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR), help="Data directory")
    run_parser.add_argument("--out", default=None, help="Also write the JSON record to this path")
    run_parser.add_argument(
        "--llm",
        action="store_true",
        help="Optionally rewrite the summary with Gemini (needs GEMINI_API_KEY)",
    )
    args = parser.parse_args(argv)

    if args.command == "run":
        alert = Alert.from_dict(json.loads(Path(args.alert).read_text(encoding="utf-8")))
        agent = build_agent(Path(args.data_dir))
        record = agent.run(alert)
        record_dict = record.to_dict()

        summary_source = "deterministic"
        if args.llm:
            llm_text = gemini_summary(record_dict)
            if llm_text:
                record_dict["summary"] = llm_text
                summary_source = "gemini"
        record_dict["summary_source"] = summary_source

        for step in record.steps:
            print(f"[step] {step}")
        print()
        print(json.dumps(record_dict, indent=2))
        print()
        print(f"HANDOFF SUMMARY ({summary_source}): {record_dict['summary']}")
        if args.out:
            Path(args.out).write_text(json.dumps(record_dict, indent=2), encoding="utf-8")
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
