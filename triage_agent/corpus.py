"""Loading of the bundled sample corpus: runbooks and historical incidents.

Runbooks are markdown files with a small YAML-like front matter block. The
parser here intentionally supports only the subset of front matter used by
the bundled runbooks (scalars, inline lists, and a list of flat action maps),
so the project has no YAML dependency.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Runbook, RunbookAction

_FRONT_MATTER_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)


def _parse_front_matter(text: str) -> tuple[dict, str]:
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        raise ValueError("runbook is missing front matter")
    raw, body = match.group(1), match.group(2).strip()
    meta: dict = {}
    current_action: dict | None = None
    in_actions = False
    for line in raw.splitlines():
        if not line.strip():
            continue
        if line.startswith("actions:"):
            in_actions = True
            meta["actions"] = []
            continue
        if in_actions and line.startswith("  - "):
            current_action = {}
            meta["actions"].append(current_action)
            key, _, value = line[4:].partition(":")
            current_action[key.strip()] = value.strip()
            continue
        if in_actions and line.startswith("    ") and current_action is not None:
            key, _, value = line.strip().partition(":")
            current_action[key.strip()] = value.strip()
            continue
        in_actions = False
        key, _, value = line.partition(":")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            items = [item.strip() for item in value[1:-1].split(",") if item.strip()]
            meta[key.strip()] = items
        else:
            meta[key.strip()] = value
    return meta, body


def load_runbook(path: Path) -> Runbook:
    meta, body = _parse_front_matter(path.read_text(encoding="utf-8"))
    actions = [
        RunbookAction(
            id=a["id"],
            kind=a["kind"],
            safety=a["safety"],
            description=a["description"],
        )
        for a in meta.get("actions", [])
    ]
    return Runbook(
        id=meta["id"],
        title=meta["title"],
        service=meta["service"],
        severity_hint=meta.get("severity_hint"),
        checks=meta.get("checks", []),
        actions=actions,
        body=body,
    )


def load_runbooks(runbook_dir: Path) -> list[Runbook]:
    return [load_runbook(p) for p in sorted(runbook_dir.glob("*.md"))]


def load_incidents(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["incidents"]
