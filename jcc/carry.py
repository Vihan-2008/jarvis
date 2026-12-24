"""Carrying on with a request after a usage limit: the requests that wait, in the order they were made, and what had
already been done for each one.

Two rules live here because the whole feature stands on them:
- In one chat, what was asked first is answered first. Requests sent while another one waits join the queue behind it.
- What reaches other people, deletes or pays is never done twice by itself. Every such step is written down at the moment
  it is let through (it may have happened, even if the AI never heard back). When the request is carried on with, by the
  same AI or another one, the next such step is always its owner's to say yes to again, whatever they said before.
"""
from __future__ import annotations

import hashlib
import json

from jcc.redact import redact

MOST_MATERIAL = 18_000         # characters of what was attached: as much as an AI is given of it (see Assistant._compose)
MOST_WAITING = 50              # requests that may wait in one chat
STOPPED = "You pressed Stop, so this was not done. Send it again if you still want it."


def mark(tool: str, args) -> str:
    """The same step with the same details has the same mark. The details themselves are not kept."""
    words = json.dumps([str(tool), args if isinstance(args, dict) else {}], sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(words.encode("utf-8")).hexdigest()[:24]


def words(decision) -> str:
    """One such step in a line, as its owner was (or would have been) asked about it."""
    asked = str(decision.question or "").strip()
    asked = asked[8:] if asked.startswith("Shall I ") else asked
    detail = " ".join(str(decision.detail or "").split())
    return redact((asked.rstrip("?") + (": " + detail if detail else ""))[:220])


def again(done: list[dict], tool: str, args) -> dict | None:
    """What its owner is asked before one more such step in a request that is being carried on with: {"question", "detail"}.
    None: nothing of the kind had been done, so the usual rules are enough."""
    if not done:
        return None
    twin = next((row for row in done if row.get("mark") == mark(tool, args)), None)
    if twin:
        return {"question": "This may already have been done before the usage limit. Do it again?", "detail": "It was: " + str(twin.get("words") or "")}
    before = "; ".join(str(row.get("words") or "") for row in done[-3:])
    return {"question": "", "detail": "\nAlready done for this request before the usage limit: " + before}


def ordered(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda row: (float(row.get("asked") or 0), str(row.get("id"))))


def first(rows: list[dict]) -> list[dict]:
    """The one request of each chat whose turn it is."""
    out, seen = [], set()
    for row in ordered(rows):
        if row["chat"] not in seen:
            seen.add(row["chat"])
            out.append(row)
    return out


def load(rows) -> list[dict]:
    """What was kept on disk, less anything that is not a request."""
    if not isinstance(rows, list):
        return []
    good = []
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(name), str) and row[name] for name in ("id", "chat", "text")):
            continue
        if isinstance(row.get("until"), bool) or not isinstance(row.get("until"), (int, float)):
            continue
        if not isinstance(row.get("asked"), (int, float)):
            row = {**row, "asked": 0}
        good.append(row)
    return ordered(good)
