"""When an AI account runs out part of the way through a task: which other model carries it on.

The owner's rule: "if I run out of Claude usage during a task, switch to another AI account if one is connected and carry
on, if it is a similarly competent model; if not, ask me whether to switch to the next best one or to stop and wait for the
limit to reset."

So every model JARVIS can reach is put in a tier (TIERS, the one place to edit), and when the model at work hits its usage
limit (classify) the next one is chosen by choose():

- another model of the same tier or a better one, on an account that is not out: "switch", carried on at once;
- only weaker ones: "ask", naming the best of them and when the limit resets;
- nothing at all: "wait" for the reset.

A brief "slow down" (a 429 or "too many requests" that clears in a minute or two) is not running out: classify() calls it
"transient", and the same model is simply tried again.

Used by the assistant (jcc/assistant.py: chat and voice) and by the coding jobs (jcc/jobrunner.py).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

TOP, MID, FAST, UNKNOWN = 3, 2, 1, 0
NAMES = {TOP: "top", MID: "mid", FAST: "fast", UNKNOWN: "unknown"}

# (pattern over "provider:model" in lower case, tier). Checked in order: the first match wins. Families, not versions, so a
# new release of a family lands in the same tier without an edit here. A model no line knows is UNKNOWN: never switched to
# without asking. (Model names as Claude Code, Codex and Grok list them on this PC: Claude Fable/Opus/Sonnet/Haiku; GPT-6.x
# Astra/Sol/Terra/Luna; Grok 4.x, its "fast" and "mini" kinds. Key services name their models their own way.)
TIERS: list[tuple[str, int]] = [
    # Claude, through Claude Code or any service that offers it
    (r"fable|opus", TOP),
    (r"sonnet", MID),
    (r"haiku", FAST),
    # GPT through the owner's ChatGPT account (Codex): Astra is the frontier model, Sol the go-to one, Terra the efficient
    # one, Luna the light one. Codex's "default" is the go-to model its plan gives (see tier()).
    (r"astra", TOP),
    (r"\bsol\b|-sol\b|terra", MID),
    (r"luna", FAST),
    # GPT through an OpenAI key
    (r"gpt-oss-?20b", FAST),
    (r"gpt-oss-?120b", MID),
    (r"gpt-[\d.]+o?-?(?:mini|nano)|-mini\b|-nano\b|\bmini\b|\bnano\b", FAST),
    (r"gpt-[\d.]+-pro|(?:^|[:/])o\d+(?:-pro)?$", TOP),
    (r"gpt-[5-9][\d.]*$|gpt-[5-9][\d.]*-(?:chat|latest|codex)", TOP),
    (r"gpt-", MID),
    # Grok (xAI): the main model is frontier; its fast and code kinds are lighter
    (r"grok.*(?:fast|code)", MID),
    (r"grok", TOP),
    # Gemini (Google)
    (r"gemini.*(?:flash-?lite|flash-8b)", FAST),
    (r"gemini.*(?:flash|helium|hydrogen)", MID),
    (r"gemini.*(?:pro|ultra|deep-?think|neon|carbon)", TOP),
    # Others
    (r"deepseek.*(?:reasoner|r1)", TOP),
    (r"deepseek", MID),
    (r"mistral.*large|magistral.*medium", MID),
    (r"mistral.*(?:small|tiny|7b)|ministral", FAST),
    (r"mistral|codestral", MID),
    (r"kimi|moonshot", MID),
    (r"command-a|command-r-plus", MID),
    (r"command", FAST),
    (r"llama.*(?:405b|70b)|qwen.*(?:235b|72b|coder)", MID),
    (r"\b\d{1,2}(?:\.\d)?b\b|llama|gemma|phi|qwen", FAST),
]

# Running out, in words the services and coding apps use (agents.LIMIT_PATTERNS finds any limit at all; these say it is the
# allowance that is used up, not a request to slow down for a moment).
USAGE = re.compile(r"usage limit|usage cap|quota|hit your (?:[\w-]+ ){0,3}limit|limit reached|reached (?:your|the) (?:[\w-]+ ){0,3}limit|"
                   r"\b(?:5-hour|five-hour|weekly|daily|session|monthly|opus|sonnet) limit\b|out of (?:credits|messages|usage)|"
                   r"insufficient[_ ](?:quota|credits|balance)|credit balance|billing|resource[_ ]exhausted|\blimit\b.{0,30}\bresets?\b", re.I)
SLOW_DOWN = re.compile(r"\b429\b|too many requests|rate[- ]limit|slow down|overloaded|try again (?:in|shortly|later)", re.I)
SHORT = 300.0        # a wait shorter than this (seconds) is a pause for breath, not a used-up allowance


def tier(provider: str, model: str) -> int:
    """How capable a model is: TOP, MID, FAST, or UNKNOWN when nothing here knows it."""
    text = (str(provider or "") + ":" + str(model or "")).lower()
    if str(model or "").lower() in ("", "default") and str(provider).lower() in ("chatgpt", "codex", "claude"):
        return MID                  # the app's own pick when none is named: its everyday model (Codex's Sol, Claude Code's Sonnet)
    for pattern, level in TIERS:
        if re.search(pattern, text):
            return level
    return UNKNOWN


def classify(text: str, until: float | None = None, now: float | None = None) -> str:
    """What a limit message means: "usage" (the allowance is used up until it resets), "transient" (asked to wait a moment:
    the same model is tried again) or "" (not a limit at all)."""
    now = time.time() if now is None else now
    text = str(text or "")
    soon = until is not None and until - now <= SHORT
    if USAGE.search(text) and not (soon and not re.search(r"usage|quota|credit|weekly|monthly|daily|5-hour|five-hour", text, re.I)):
        return "usage"
    if until is not None and until - now > SHORT:
        return "usage"
    if SLOW_DOWN.search(text):
        return "transient"
    from jcc.agents import is_limit_message
    return "usage" if is_limit_message(text) else ""


@dataclass
class Choice:
    action: str                      # "switch", "ask" or "wait"
    to: tuple | None = None          # the model to carry on with (switch), or the best weaker one offered (ask)
    tier: int = UNKNOWN              # the tier of the model that ran out
    to_tier: int = UNKNOWN
    rest: list = field(default_factory=list)    # the other candidates, best first, after the one chosen


def choose(running: tuple[str, str], candidates: list[tuple], key=lambda c: (c[-2], c[-1])) -> Choice:
    """The model that carries on after `running` (provider, model) ran out. candidates: what can answer right now, in the
    order the caller prefers them; key(candidate) gives its (provider, model). The first in that order that is as able or
    better is taken (the caller's order already puts the owner's own accounts before keys that cost money)."""
    level = tier(*running)
    rated = [(tier(*key(c)), i, c) for i, c in enumerate(candidates)]
    good = [c for t, _, c in rated if t >= level and t > UNKNOWN]
    if good:
        picked = good[0]
        return Choice("switch", picked, level, tier(*key(picked)), [c for c in candidates if c is not picked])
    weaker = sorted(((-t, i, c) for t, i, c in rated), key=lambda r: (r[0], r[1]))
    if weaker:
        picked = weaker[0][2]
        return Choice("ask", picked, level, tier(*key(picked)), [c for _, _, c in weaker[1:]])
    return Choice("wait", None, level)



# ---------------------------------------------------------------------- coding jobs (jcc/jobrunner.py, jcc/job_control.py)
# A job keeps what was decided in failover.json in its own folder: {"pending": {...}} while it asks, {"allow": {...}} once
# its owner said switch (for the rest of that job), {"wait": {...}} once they said wait (until the reset).
FILE = "failover.json"


def job_state(workdir) -> dict:
    import json
    try:
        saved = json.loads((workdir / FILE).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def job_save(workdir, state: dict) -> None:
    import json
    from jcc.vault import atomic_write
    atomic_write(workdir / FILE, json.dumps(state))


def model_label(cfg, agent: str, model: str) -> str:
    """A coding agent's model as the owner knows it: "Claude Opus", "GPT-6.2-Astra"."""
    try:
        from jcc import models
        found = next((m["label"] for m in models.catalog(cfg) if m["provider"] == agent and m["model"] == model), "")
    except Exception:  # noqa: BLE001 - only a name
        found = ""
    return found or (agent.title() + (" (" + model + ")" if model else ""))


def job_words(cfg, pending: dict) -> dict:
    """The question a job asks when only a weaker model is left: what it says, and what its two answers say."""
    from jcc.assistant import clock
    gone, name = pending["from"][0], model_label(cfg, *pending["to"])
    lead = "Claude" if gone == "claude" else model_label(cfg, *pending["from"])
    when = clock(float(pending["until"]))
    return {"question": f"{lead} has reached its limit. Switch this job to {name}?",
            "detail": f"It is less capable than {lead}, so the result may not be as good.",
            "yes": f"Switch to {name}", "no": f"Wait until {when}",
            "why": f"If you wait, I will carry on with the job by myself at {when}."}
