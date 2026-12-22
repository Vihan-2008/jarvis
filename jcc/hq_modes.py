"""Which model does which job in a Projects workspace (jcc/hq.py): the three ready-made modes, Custom, and the ChatGPT fallback.

A mode names a STRENGTH for each seat, never a model: the manager of the project, the lead of each thread, and the agents
for easy, medium and hard tasks. The strength is turned into a real model only when it is needed, from the models this
PC's Claude Code or Codex really offers (jcc/models.py), so a newer model of the same family is used as soon as it is there.

    light     Claude Haiku      GPT Luna
    balanced  Claude Sonnet     GPT Sol
    strong    Claude Opus       GPT Astra
    frontier  Claude Fable      GPT Astra (thinking harder)

Claude is used when Claude Code is here; when only ChatGPT is connected (through Codex), the same mode is played with GPT
models, and the project is told so. Custom names a real model (and effort) for each seat, from the catalog.
"""
from __future__ import annotations

import re

from jcc import system

SEATS = ("manager", "lead", "easy", "medium", "hard")
TITLES = {"manager": "Project manager", "lead": "Thread lead", "easy": "Easy tasks", "medium": "Medium tasks", "hard": "Hard tasks"}
DIFFICULTIES = ("easy", "medium", "hard")
EFFORTS = ("low", "medium", "high", "xhigh", "max")

# seat: (strength, effort). "" effort: the model's own usual (Haiku has no levels at all).
PRESETS: dict[str, dict] = {
    "simple": {"name": "Simple", "about": "Quick and light on your allowance. Sonnet manages, Haiku does the work, and Sonnet takes the hard tasks.",
               "seats": {"manager": ("balanced", "medium"), "lead": ("light", ""), "easy": ("light", ""), "medium": ("light", ""),
                         "hard": ("balanced", "medium")}},
    "complex": {"name": "Complex", "about": "For real projects. Opus manages and reviews, Sonnet leads the threads, and each task gets the model it needs.",
                "seats": {"manager": ("strong", "high"), "lead": ("balanced", "medium"), "easy": ("light", ""), "medium": ("balanced", "medium"),
                          "hard": ("strong", "high")}},
    "advanced": {"name": "Advanced", "about": "The most capable work. Opus manages, leads every thread and does the hard tasks, thinking harder on them.",
                 "seats": {"manager": ("strong", "high"), "lead": ("strong", "high"), "easy": ("balanced", "low"), "medium": ("strong", "medium"),
                           "hard": ("strong", "xhigh")}},
}
MODES = (*PRESETS, "custom")

FAMILIES = {"claude": {"light": "haiku", "balanced": "sonnet", "strong": "opus", "frontier": "fable"},
            "codex": {"light": "luna", "balanced": "sol", "strong": "astra", "frontier": "astra"}}
# GPT has no lighter step below Luna's lowest effort, and no Fable: the frontier seat is Astra thinking one step harder.
CODEX_EFFORT = {"": "low"}
PROVIDER_NAMES = {"claude": "Claude", "codex": "ChatGPT"}


def providers_here(cfg) -> list[str]:
    """The services that can do the work on this PC, the usual one first."""
    from jcc.agents import available
    found = []
    for name in ("claude", "codex"):
        agent = cfg.agents.get(name)
        try:
            if agent and available(agent):
                found.append(name)
        except Exception:  # noqa: BLE001 - a tool that cannot be looked for is not here
            continue
    return found


def _version(row: dict) -> tuple:
    found = re.findall(r"\d+(?:\.\d+)*", row.get("label") or "") or re.findall(r"\d+(?:\.\d+)*", row.get("model") or "")
    try:
        return tuple(int(part) for part in found[0].split(".")) if found else (0,)
    except ValueError:
        return (0,)


def pick(catalog: list[dict], provider: str, strength: str) -> dict | None:
    """The newest model of the family that plays this strength for this provider, or None when there is none."""
    family = FAMILIES[provider][strength]
    rows = [m for m in catalog if m.get("provider") == provider and re.search(r"(?:^|[^a-z])" + family + r"(?:$|[^a-z])", (m["model"] + " " + m["label"]).lower())]
    if not rows:
        return None
    alias = next((m for m in rows if m["model"] == family), None)      # Claude Code's own name for the newest one ("opus")
    return alias or max(rows, key=_version)


def clamp(effort: str, offered: list[str]) -> str:
    """The effort asked for, or the nearest one the model takes below it (above, when none is below). "" means the model's own usual."""
    if not effort or not offered:
        return ""
    if effort in offered:
        return effort
    rank = {e: i for i, e in enumerate(EFFORTS)}
    want = rank.get(effort, 1)
    known = sorted((e for e in offered if e in rank), key=rank.get)
    below = [e for e in known if rank[e] <= want]
    return (below[-1] if below else known[0]) if known else ""


def _harder(effort: str) -> str:
    return EFFORTS[min(EFFORTS.index(effort) + 1, len(EFFORTS) - 1)] if effort in EFFORTS else "high"


def resolve(cfg, mode: str, custom: dict | None = None, provider: str = "auto", catalog: list[dict] | None = None,
            here: list[str] | None = None) -> dict:
    """Each seat of a mode as the real model and effort it gets on this PC: {"provider", "fallback", "seats": {seat: {...}}}.
    Raises ValueError (a plain sentence for the owner) when nothing can do the work."""
    from jcc import models
    if mode not in MODES:
        raise ValueError("Choose Simple, Complex, Advanced or Custom.")
    catalog = catalog if catalog is not None else models.catalog(cfg)
    here = here if here is not None else providers_here(cfg)
    if mode == "custom":
        seats = {}
        for seat in SEATS:
            choice = (custom or {}).get(seat) or {}
            row = next((m for m in catalog if m["id"] == choice.get("model")), None)
            if not row:
                raise ValueError(f"Choose a model for {TITLES[seat].lower()}.")
            if row["provider"] not in here:
                raise ValueError(f"{row['label']} is not connected on this {system.computer()}. Choose another model for {TITLES[seat].lower()}.")
            seats[seat] = _seat(row, clamp(str(choice.get("effort") or ""), row["efforts"]))
        used = {s["provider"] for s in seats.values()}
        return {"mode": mode, "provider": used.pop() if len(used) == 1 else "mixed", "fallback": False, "seats": seats}
    wanted = provider if provider in FAMILIES else "auto"
    order = [wanted] if wanted != "auto" else ["claude", "codex"]
    chosen = next((p for p in order if p in here), None)
    if not chosen:
        if wanted != "auto":
            raise ValueError(f"{PROVIDER_NAMES[wanted]} is not connected on this {system.computer()}. Connect it, or let JARVIS choose.")
        raise ValueError("Neither Claude nor ChatGPT is connected, so nobody can do the work. Connect one in Settings, AI models & accounts.")
    seats = {}
    for seat, (strength, effort) in PRESETS[mode]["seats"].items():
        row = pick(catalog, chosen, strength) or pick(catalog, chosen, "strong" if strength == "frontier" else "balanced")
        if not row:
            raise ValueError(f"No {PROVIDER_NAMES[chosen]} model for {TITLES[seat].lower()} was found on this {system.computer()}.")
        if chosen == "codex":
            effort = CODEX_EFFORT.get(effort, effort)
            if strength == "frontier":
                effort = _harder(effort)
        seats[seat] = _seat(row, clamp(effort, row["efforts"]))
    return {"mode": mode, "provider": chosen, "fallback": chosen != "claude" and wanted == "auto", "seats": seats}


def _seat(row: dict, effort: str) -> dict:
    return {"id": row["id"], "provider": row["provider"], "model": row["model"], "label": row["label"], "effort": effort}


def check_custom(cfg, custom) -> dict:
    """A Custom mode as the owner set it, checked: {seat: {"model": catalog id, "effort": level or ""}}."""
    if not isinstance(custom, dict):
        raise ValueError("Choose a model for every seat.")
    cleaned = {}
    for seat in SEATS:
        choice = custom.get(seat)
        if not isinstance(choice, dict) or not isinstance(choice.get("model"), str):
            raise ValueError(f"Choose a model for {TITLES[seat].lower()}.")
        effort = str(choice.get("effort") or "")
        if effort and effort not in EFFORTS:
            raise ValueError("That is not a level of effort.")
        cleaned[seat] = {"model": choice["model"][:120], "effort": effort}
    return cleaned


def table(cfg) -> dict:
    """What the window shows when a mode is chosen: each preset as it plays on this PC, and every model for Custom."""
    from jcc import models
    catalog = models.catalog(cfg)
    here = providers_here(cfg)
    shown = {}
    for key, preset in PRESETS.items():
        row = {"name": preset["name"], "about": preset["about"]}
        try:
            row.update(resolve(cfg, key, catalog=catalog, here=here))
        except ValueError as problem:
            row["error"] = str(problem)
        shown[key] = row
    return {"modes": shown, "here": here, "seats": [{"key": s, "title": TITLES[s]} for s in SEATS],
            "models": [{"id": m["id"], "label": m["label"], "provider": m["provider"], "efforts": m["efforts"], "about": m.get("about", "")}
                       for m in catalog if m["provider"] in here]}
