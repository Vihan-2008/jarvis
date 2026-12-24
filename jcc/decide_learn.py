"""How the decision about who was spoken to (jcc/decide.py) learns from its owner, without training any model.

1. Examples. The owner's labels are kept on this PC: their own corrections until they reset what was learned (at most
   5,000), and the AI's confident calls nobody corrected for 30 days, in the local decision log. With each new question go the 6 to 8 most alike of them, with the right answer: as many said to
   JARVIS as not, and always the newest corrections. Alike means sharing words and bits of words (TF-IDF over character
   n-grams and words), computed here from the standard library.
2. Levels fitted to the owner. From 100 labels on, the level at which an overheard line is answered, and the one below
   which it is dropped without a hint, are fitted to the labels so that answered side talk stays at about 5% or less. The
   answer level is never set below 0.6. Refitted once a day, or after every 25 new corrections.
3. Measured before it is trusted. The newest 20% of the labels are held out; new levels, or a new number of examples,
   replace the old ones only when they do at least as well on those. The ones before are kept, to go back to.

Only the labelled lines kept on this PC are used. "Reset what it learned" forgets everything learned up to now: the kept
corrections are deleted, with the decisions they corrected, and older labels in the 30-day record no longer count (later
labels count again). The record's own switch keeps or stops it.
"""
from __future__ import annotations

import heapq
import json
import math
import re
import threading
import time
from collections import Counter

from jcc.vault import atomic_write

MIN_LABELS = 100              # labels needed before the levels are fitted
REFIT_AFTER = 25              # ...refitted after this many new corrections
REFIT_EVERY = 86400.0         # ...or once a day
HOLDOUT = 0.2                 # the newest fifth of the labels judges any change
SIDE_TALK = 0.05              # answered side talk at most this often
FLOOR = 0.6                   # the answer level is never fitted below this
SHOTS = (6, 8)                # how many examples go with a question
RECENT = 14 * 86400.0         # corrections this new are always among the examples
RECENT_MOST = 2
KNN_TEST = 250                # at most this many of the newest held-out labels judge the number of examples
_lock = threading.Lock()
_refitting = set()


# ---------------------------------------------------------------------- what was learned
def _path(cfg):
    return cfg.state_dir / "decider-learned.json"


def state(cfg) -> dict:
    """{"reset_at", "tuning" ("auto" or "hand"), "answer", "hint" (fitted, or None), "shots", "fitted_at", "strong_at_fit",
    "previous" (what was in use before the last change), "checked" (the last measurement)}."""
    out = {"reset_at": 0.0, "tuning": "auto", "answer": None, "hint": None, "shots": SHOTS[0], "fitted_at": 0.0, "strong_at_fit": 0,
           "previous": None, "checked": None}
    path = _path(cfg)
    try:
        saved = json.loads(path.read_text("utf-8")) if path.exists() else None
    except (OSError, ValueError):
        saved = {}
    if saved is None:
        # (Before 0.1.47 the owner could only set the levels by hand: levels they changed stay theirs.)
        from jcc import decide
        try:
            raw = json.loads((cfg.state_dir / "decider.json").read_text("utf-8"))
        except (OSError, ValueError):
            raw = {}
        raw = raw if isinstance(raw, dict) else {}
        if any(isinstance(raw.get(k), (int, float)) and raw.get(k) != decide.DEFAULTS[k] for k in ("answer", "hint", "quick")):
            out["tuning"] = "hand"
        return out
    if not isinstance(saved, dict):
        return out
    for key in ("reset_at", "fitted_at"):
        if isinstance(saved.get(key), (int, float)):
            out[key] = float(saved[key])
    if saved.get("tuning") in ("auto", "hand"):
        out["tuning"] = saved["tuning"]
    if _level(saved.get("answer")) and _level(saved.get("hint")):
        out["answer"], out["hint"] = max(FLOOR, float(saved["answer"])), min(float(saved["hint"]), max(FLOOR, float(saved["answer"])))
    if saved.get("shots") in SHOTS:
        out["shots"] = saved["shots"]
    if isinstance(saved.get("strong_at_fit"), int):
        out["strong_at_fit"] = saved["strong_at_fit"]
    for key in ("previous", "checked"):
        if isinstance(saved.get(key), dict):
            out[key] = saved[key]
    return out


def _level(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0.0 < value < 1.0


def _save(cfg, now: dict) -> None:
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(_path(cfg), json.dumps(now))


def fitted(cfg) -> dict | None:
    """The levels fitted to the owner, when they are the ones in use ({"answer", "hint"}); else None."""
    now = state(cfg)
    return {"answer": now["answer"], "hint": now["hint"]} if now["tuning"] == "auto" and now["answer"] is not None else None


def by_hand(cfg) -> None:
    """The owner set a level themselves: theirs are used, and kept, until they choose Automatic again."""
    with _lock:
        now = state(cfg)
        now["tuning"] = "hand"
        _save(cfg, now)


def set_tuning(cfg, value: str) -> dict:
    if value not in ("auto", "hand"):
        raise ValueError("That is not a setting JARVIS knows.")
    with _lock:
        now = state(cfg)
        now["tuning"] = value
        _save(cfg, now)
    return now


def reset(cfg, now: float | None = None) -> dict:
    """Forget what was learned: the examples and the fitted levels. Labels given from now on count again."""
    with _lock:
        old = state(cfg)
        fresh = {"reset_at": time.time() if now is None else now, "tuning": old["tuning"], "answer": None, "hint": None, "shots": SHOTS[0],
                 "fitted_at": 0.0, "strong_at_fit": 0, "previous": None, "checked": None}
        _save(cfg, fresh)
    from jcc import decide
    decide.DecisionLog(cfg).forget_corrections()
    return fresh


def rollback(cfg) -> bool:
    """Go back to the levels and number of examples in use before the last accepted change."""
    with _lock:
        now = state(cfg)
        before = now.get("previous")
        if not before:
            return False
        now.update({"answer": before.get("answer"), "hint": before.get("hint"), "shots": before.get("shots", SHOTS[0]), "previous": None})
        _save(cfg, now)
    return True


# ---------------------------------------------------------------------- the labels
def pool(cfg, log=None, now: float | None = None) -> list[dict]:
    """The labelled "was it said to JARVIS" lines since the last reset, oldest first."""
    from jcc import decide
    log = log or decide.DecisionLog(cfg)
    since = state(cfg)["reset_at"]
    rows = [r for r in log.labelled(now) if r.get("kind") == "addressed" and isinstance(r.get("label"), bool)
            and float(r.get("at") or 0) > since and str(r.get("text") or "").strip()]
    return sorted(rows, key=lambda r: float(r.get("at") or 0))


def summary(cfg, log=None) -> dict:
    """For Settings and `jcc decisions status`."""
    rows = pool(cfg, log)
    now = state(cfg)
    return {"corrections": sum(1 for r in rows if r.get("source") == "owner"), "labels": len(rows),
            "tuned": now["answer"] is not None, "tuning": now["tuning"], "answer": now["answer"], "hint": now["hint"], "shots": now["shots"]}


# ---------------------------------------------------------------------- what is alike
def _features(text: str) -> Counter:
    low = " ".join(re.findall(r"[\w']+", str(text).lower()))
    padded = " " + low + " "
    out = Counter("w:" + word for word in low.split())
    for n in (3, 4, 5):
        out.update(padded[i:i + n] for i in range(max(0, len(padded) - n + 1)))
    return out


class Index:
    """TF-IDF vectors of the labelled lines, for finding the ones most like a new line."""

    _last: tuple = (None, None, None)       # (the lines it was built from, idf, vectors): kept corrections only change now and then

    def __init__(self, rows: list[dict]):
        self.rows = rows
        key = hash(tuple((r.get("id"), r.get("text", "")) for r in rows))
        with _lock:
            built, idf, vectors = Index._last
        if built == key:
            self.idf, self.vectors = idf, vectors
            return
        docs = [_features(r.get("text", "")) for r in rows]
        seen = Counter()
        for doc in docs:
            seen.update(doc.keys())
        n = len(docs)
        self.idf = {term: math.log((1 + n) / (1 + count)) + 1.0 for term, count in seen.items()}
        self.vectors = [self._weigh(doc) for doc in docs]
        with _lock:
            Index._last = (key, self.idf, self.vectors)

    def _weigh(self, doc: Counter) -> dict:
        vector = {term: (1 + math.log(count)) * self.idf.get(term, math.log(1 + len(self.rows)) + 1.0) for term, count in doc.items()}
        norm = math.sqrt(sum(v * v for v in vector.values())) or 1.0
        return {term: v / norm for term, v in vector.items()}

    def alike(self, text: str) -> list[tuple[float, dict]]:
        """Every row with how alike it is to `text` (0 to 1), most alike first."""
        query = self._weigh(_features(text))
        scored = []
        for row, vector in zip(self.rows, self.vectors):
            small, big = (query, vector) if len(query) < len(vector) else (vector, query)
            scored.append((sum(v * big.get(term, 0.0) for term, v in small.items()), row))
        return sorted(scored, key=lambda pair: -pair[0])

    def top(self, text: str, k: int) -> list[tuple[float, dict]]:
        """The k rows most like `text`, most alike first."""
        query = self._weigh(_features(text))
        scored = []
        for i, vector in enumerate(self.vectors):
            small, big = (query, vector) if len(query) < len(vector) else (vector, query)
            scored.append((sum(v * big.get(term, 0.0) for term, v in small.items()), i))
        return [(score, self.rows[i]) for score, i in heapq.nlargest(k, scored, key=lambda pair: pair[0])]


def choose(rows: list[dict], text: str, k: int, now: float | None = None) -> list[dict]:
    """The k labelled rows to show with a question about `text`: the newest corrections, then as many said to JARVIS as
    not, each the most alike there is."""
    if not rows or k <= 0:
        return []
    now = time.time() if now is None else now
    recent = [r for r in rows if r.get("source") == "owner" and now - float(r.get("at") or 0) <= RECENT][-RECENT_MOST:]
    picked = {id(r) for r in recent}
    ranked = [(score, r) for score, r in Index(rows).alike(text) if id(r) not in picked]
    left = k - len(recent)
    yes = [pair for pair in ranked if pair[1]["label"] is True]
    no = [pair for pair in ranked if pair[1]["label"] is False]
    want_yes = min(len(yes), max(left // 2, left - len(no)))
    want_no = min(len(no), left - want_yes)
    chosen = recent + [r for _, r in yes[:want_yes]] + [r for _, r in no[:want_no]]
    order = {id(r): i for i, (_, r) in enumerate(ranked)}
    return sorted(chosen, key=lambda r: order.get(id(r), -1))


def as_example(row: dict) -> dict:
    context = row.get("context") if isinstance(row.get("context"), dict) else {}
    out = {"utterance": str(row.get("text") or "")[:300], "said_to_assistant": bool(row["label"])}
    if context.get("jarvis_last_said"):
        out["jarvis_last_said"] = str(context["jarvis_last_said"])[:160]
    if context.get("jarvis_was"):
        out["jarvis_was"] = str(context["jarvis_was"])[:20]
    return out


def examples(cfg, text: str, log=None) -> list[dict]:
    """The examples to send with a question about `text` (none until there are labels)."""
    rows = pool(cfg, log)
    return [as_example(r) for r in choose(rows, text, state(cfg)["shots"])]


# ---------------------------------------------------------------------- fitting and measuring
def _usable(rows: list[dict]) -> list[tuple[float, bool]]:
    """(the model's own probability, the label) for each row an AI answered."""
    out = []
    for row in rows:
        p = row.get("probabilities")
        if isinstance(p, (int, float)) and not isinstance(p, bool) and 0.0 <= p <= 1.0 and str(row.get("backend") or "") not in ("none", "off", "filter", ""):
            out.append((float(p), bool(row["label"])))
    return out


def fit(pairs: list[tuple[float, bool]]) -> dict | None:
    """The answer and hint levels for these labels: the lowest answer level (not below 0.6) at which at most 5% of the
    lines not said to JARVIS would be answered, and the highest hint level below which at most 5% of the lines said to
    JARVIS would be dropped without a word."""
    false = [p for p, label in pairs if not label]
    true = [p for p, label in pairs if label]
    if not false or not true:
        return None
    answer = 0.95
    for step in range(60, 96):
        level = step / 100
        if sum(1 for p in false if p >= level) <= SIDE_TALK * len(false):
            answer = level
            break
    hint = 0.1
    for step in range(10, int(round(answer * 100)) - 4):
        level = step / 100
        if sum(1 for p in true if p < level) <= SIDE_TALK * len(true):
            hint = level
    return {"answer": answer, "hint": min(hint, round(answer - 0.05, 2))}


def score(pairs: list[tuple[float, bool]], levels: dict) -> float:
    """How well these levels do on these labels: the share of lines said to JARVIS that are answered, less a heavy
    penalty for answering side talk above 5%, less half the share of lines said to JARVIS dropped without a hint."""
    false = [p for p, label in pairs if not label]
    true = [p for p, label in pairs if label]
    answered = sum(1 for p in true if p >= levels["answer"]) / len(true) if true else 0.0
    side = sum(1 for p in false if p >= levels["answer"]) / len(false) if false else 0.0
    dropped = sum(1 for p in true if p < levels["hint"]) / len(true) if true else 0.0
    return answered - 10 * max(0.0, side - SIDE_TALK) - 0.5 * dropped


def knn_accuracies(train: list[dict], test: list[dict], ks) -> dict:
    """A local stand-in for how much k examples help, for each k in ks: how often the label most of the k chosen
    examples carry (weighted by how alike they are) is the right one, on the newest KNN_TEST test rows, ranking each
    test row only once. Measured without asking any AI."""
    ks = tuple(ks)
    if not train or not test:
        return {k: 0.0 for k in ks}
    test = test[-KNN_TEST:]
    index, right = Index(train), Counter()
    for row in test:
        ranked = index.top(row.get("text", ""), max(ks))
        for k in ks:
            vote = sum(score if r["label"] else -score for score, r in ranked[:k])
            right[k] += (vote > 0) == bool(row["label"])
    return {k: right[k] / len(test) for k in ks}


def due(cfg, rows: list[dict] | None = None, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    rows = pool(cfg) if rows is None else rows
    if len(_usable(rows)) < MIN_LABELS:
        return False
    learned = state(cfg)
    strong = sum(1 for r in rows if r.get("source") == "owner")
    return now - learned["fitted_at"] >= REFIT_EVERY or strong - learned["strong_at_fit"] >= REFIT_AFTER


def refit(cfg, log=None, now: float | None = None, force: bool = False) -> dict:
    """Fit the levels and the number of examples, and keep them only if they do at least as well on the held-out labels
    as the ones in use. Returns what was measured ({"changed": bool, ...})."""
    from jcc import decide
    now = time.time() if now is None else now
    rows = pool(cfg, log, now)
    if not force and not due(cfg, rows, now):
        return {"changed": False, "why": "not due"}
    usable_rows = [r for r in rows if _usable([r])]
    if len(usable_rows) < MIN_LABELS:
        return {"changed": False, "why": "too few labels"}
    cut = int(len(usable_rows) * (1 - HOLDOUT))
    train, test = usable_rows[:cut], usable_rows[cut:]
    accuracy = knn_accuracies(train, test, SHOTS)      # (the slow part: measured before anything is locked)
    with _lock:
        learned = state(cfg)
        base = decide.settings(cfg)
        current = {"answer": learned["answer"] if learned["answer"] is not None else base["answer"],
                   "hint": learned["hint"] if learned["hint"] is not None else base["hint"]}
        candidate = fit(_usable(train))
        held = _usable(test)
        result = {"changed": False, "current": current, "candidate": candidate, "held_out": len(test)}
        new = dict(learned)
        if candidate:
            result["scores"] = (round(score(held, current), 4), round(score(held, candidate), 4))
            if score(held, candidate) >= score(held, current) and candidate != current:
                new.update(candidate)
                result["changed"] = True
        # The number of examples: judged the same way, on labels the examples could not have been drawn from.
        best = max(SHOTS, key=lambda k: (accuracy[k], k == learned["shots"]))
        if accuracy[best] >= accuracy[learned["shots"]] and best != learned["shots"]:
            new["shots"] = best
            result["changed"] = True
        result["shots"] = {str(k): round(v, 4) for k, v in accuracy.items()}
        if result["changed"]:
            new["previous"] = {"answer": learned["answer"], "hint": learned["hint"], "shots": learned["shots"], "at": now}
        new["fitted_at"] = now
        new["strong_at_fit"] = sum(1 for r in rows if r.get("source") == "owner")
        new["checked"] = {k: v for k, v in result.items() if k in ("scores", "shots", "held_out", "changed")}
        _save(cfg, new)
    return result


def refit_soon(cfg, log=None) -> None:
    """Refit in the background when it is due (never twice at once)."""
    key = str(cfg.state_dir)
    if key in _refitting:
        return
    try:
        if not due(cfg, pool(cfg, log)):
            return
    except (OSError, ValueError):
        return
    _refitting.add(key)

    def work():
        try:
            refit(cfg, log)
        except (OSError, ValueError):
            pass
        finally:
            _refitting.discard(key)
    threading.Thread(target=work, daemon=True, name="decider-refit").start()
