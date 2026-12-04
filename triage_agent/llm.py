"""Optional LLM enhancement: a Gemini-written handoff summary.

This is strictly optional. The agent's default path is deterministic and
needs no API key and no network. If ``GEMINI_API_KEY`` is present in the
environment *and* the caller passes ``--llm``, the deterministic summary
is replaced by a Gemini-generated one over the same structured record.
Any failure (no key, network error, bad response) falls back silently to
the deterministic summary; the record notes which path produced the text.
"""

from __future__ import annotations

import json
import os
import urllib.request

_ENDPOINT = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.0-flash:generateContent"
)


def gemini_summary(record: dict, timeout: float = 20.0) -> str | None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    prompt = (
        "Write a short on-call handoff summary (max 120 words) from this "
        "incident triage record. State the decision, the key evidence, any "
        "blocked actions, and what a human should do next.\n\n"
        + json.dumps(record, indent=2)
    )
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    request = urllib.request.Request(
        f"{_ENDPOINT}?key={api_key}",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None
