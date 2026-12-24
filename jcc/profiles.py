"""More than one account of the same AI: a work and a personal Claude account, say. Its owner chooses which one is used.

JARVIS never changes from one account to another of the same AI by itself, and never offers to when an account reaches
its usage limit. The companies' rules do not allow accounts to be used to get around a limit (RULES below, with links),
and an account used that way can be closed. At a limit JARVIS waits for the reset, or another AI answers.

How accounts are kept apart:
- The account that was there first is "" and nothing about it changes: its tool goes on using its own usual folder.
- Every other Claude or ChatGPT account has a folder of its own in JARVIS's data, given to Claude Code as
  CLAUDE_CONFIG_DIR and to Codex as CODEX_HOME (their makers' own way of keeping accounts apart). The tool signs in there
  and keeps its tokens there or in the system's key store, as it always does. JARVIS never reads or copies them.
- Every other key of a service has a name of its own in the system's key store.
- A chat keeps the accounts it began with, until its owner moves it. Limits and allowances are noted for each account.

What is not kept apart: JARVIS's own notes and memory. They belong to the person, not to an account.

Which accounts count at any moment: those given to `within` (a chat's own, on this thread), then those of this process
(`only`, a coding job's), then the ones in use for new chats.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import secrets as _rand
import shutil
import threading
import time
from pathlib import Path

from jcc.vault import atomic_write, read_json

FOLDERS = {"claude": "CLAUDE_CONFIG_DIR", "codex": "CODEX_HOME"}       # accounts you sign in to, and what tells the tool its folder
MOST = 6                                                                # accounts of one AI, the first one included
IDENT = re.compile(r"[0-9a-f]{8}")
# Signing in with one of these would be another account than the folder's: never passed on to an added account.
OTHER_SIGN_INS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN")
# What each company's own terms say about more than one account (read on 24 December 2026). "one": only one is allowed.
_LIMITS = "does not allow accounts to be used to get around its limits"
_SILENT = "does not say whether accounts may be switched at a limit, so JARVIS does not do it"
RULES: dict[str, dict] = {
    "claude": {"says": "Anthropic " + _LIMITS, "link": "https://www.anthropic.com/legal/aup"},
    "codex": {"says": "OpenAI " + _LIMITS, "link": "https://openai.com/policies/terms-of-use/"},
    "openai": {"says": "OpenAI " + _LIMITS, "link": "https://openai.com/policies/services-agreement/"},
    "gemini": {"says": "Google " + _LIMITS, "link": "https://developers.google.com/terms"},
    "groq": {"says": "Groq " + _LIMITS, "link": "https://console.groq.com/docs/legal/ai-policy"},
    "cerebras": {"says": "Cerebras " + _LIMITS, "link": "https://www.cerebras.ai/terms-of-service"},
    "fireworks": {"says": "Fireworks " + _LIMITS, "link": "https://fireworks.ai/terms-of-service"},
    "together": {"says": "Together " + _LIMITS, "link": "https://www.together.ai/terms-of-service"},
    "perplexity": {"says": "Perplexity " + _SILENT, "link": "https://www.perplexity.ai/hub/legal/perplexity-api-terms-of-service"},
    "mistral": {"says": "Mistral " + _SILENT, "link": "https://legal.mistral.ai/terms/commercial-terms-of-service"},
    "deepseek": {"says": "DeepSeek " + _SILENT, "link": "https://cdn.deepseek.com/policies/en-US/deepseek-open-platform-terms-of-service.html"},
    "moonshot": {"says": "Moonshot " + _SILENT, "link": "https://platform.kimi.ai/docs/agreement/modeluse"},
    "xai": {"says": "xAI " + _SILENT, "link": "https://spacexsi.com/legal/terms-of-service-enterprise"},
    "openrouter": {"one": True, "says": "OpenRouter allows one account for each person", "link": "https://openrouter.ai/terms"},
    "cohere": {"one": True, "says": "Cohere allows one account for each person", "link": "https://cohere.com/terms-of-use"},
}
_lock = threading.RLock()
_here = threading.local()
_dir: Path | None = None
_only: dict[str, str] | None = None


_checked: set = set()


def activate(state_dir) -> None:
    """Where JARVIS keeps its data (called when the settings are read): the lists of accounts are there."""
    global _dir
    _dir = Path(state_dir)
    if (_dir / "ai-accounts").is_dir() and _dir not in _checked:       # (folders made before this was looked after)
        _checked.add(_dir)
        only_mine(_dir / "ai-accounts")


def several(provider: str) -> bool:
    """May more than one account of this AI be connected here?"""
    return provider in RULES and not RULES[provider].get("one")


def only_mine(place) -> bool:
    """Make a folder, and all that is or will be in it, readable by its owner alone (and by the system and the computer's
    administrators, who can read everything anyway). True when it is so.

    A folder otherwise takes over who may read it from the one above. That is not always the owner alone: the data can
    be kept outside the owner's own folders, and some programs give accounts of their own leave to read there (Codex's
    sandbox accounts on Windows, for one). The sign-in files of an added account must not be readable by any of them."""
    place = Path(place)
    if os.name != "nt":
        try:
            place.chmod(0o700)
            return True
        except OSError:
            return False
    import ctypes
    from jcc.peer import _account_of
    me = _account_of(os.getpid())
    if not me or not place.is_dir():
        return False
    advapi32, kernel32 = ctypes.windll.advapi32, ctypes.windll.kernel32
    words = f"D:P(A;OICI;FA;;;{me})(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)"      # protected: nothing is taken over from above
    held, dacl, there, by_default = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int(), ctypes.c_int()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(ctypes.c_wchar_p(words), 1, ctypes.byref(held), None):
        return False
    try:
        if not advapi32.GetSecurityDescriptorDacl(held, ctypes.byref(there), ctypes.byref(dacl), ctypes.byref(by_default)) or not there.value:
            return False
        advapi32.SetNamedSecurityInfoW.argtypes = [ctypes.c_wchar_p, ctypes.c_int, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        advapi32.SetNamedSecurityInfoW.restype = ctypes.c_uint32
        return advapi32.SetNamedSecurityInfoW(str(place), 1, 0x00000004 | 0x80000000, None, None, dacl, None) == 0     # (and it is handed down to what is inside)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree(held)


# ---------------------------------------------------------------------- the list
def _load() -> dict:
    found = read_json(_dir / "ai-accounts.json", {}) if _dir else {}
    found = found if isinstance(found, dict) else {}
    out = {key: value if isinstance(value, dict) else {} for key, value in ((key, found.get(key)) for key in ("in_use", "first", "more", "gone"))}
    out["more"] = {provider: [row for row in rows if isinstance(row, dict) and IDENT.fullmatch(str(row.get("id"))) and isinstance(row.get("name"), str)]
                   for provider, rows in out["more"].items() if several(provider) and isinstance(rows, list)}
    return out


def _store(data: dict) -> None:
    _dir.mkdir(parents=True, exist_ok=True)
    atomic_write(_dir / "ai-accounts.json", json.dumps(data))


def _known(provider: str) -> str:
    if not several(provider):
        raise ValueError((RULES.get(provider) or {}).get("says", "Only one account of this AI can be connected") + ".")
    return provider


def _name(value) -> str:
    from jcc.redact import redact
    name = redact(" ".join(str(value or "").split()))[:40].strip()
    if not name:
        raise ValueError("Give the account a name, such as Work.")
    return name


def listing(provider: str) -> list[dict]:
    """Its accounts, the first one first: [{"id", "name", "in_use"}]."""
    data = _load()
    using = _in_use(data, provider)
    rows = [{"id": "", "name": str(data["first"].get(provider) or "Main account")}, *({"id": row["id"], "name": row["name"]} for row in data["more"].get(provider, []))]
    return [{**row, "in_use": row["id"] == using} for row in rows]


def ever() -> bool:
    """Has there ever been a second account of anything? (No: a chat need not be looked at for the accounts it uses.)"""
    return bool(_dir and (_dir / "ai-accounts.json").exists())


def with_several() -> list[str]:
    """The AIs that have more than one account here."""
    return [provider for provider, rows in _load()["more"].items() if rows]


def _in_use(data: dict, provider: str) -> str:
    ident = str(data["in_use"].get(provider) or "")
    return ident if any(row["id"] == ident for row in data["more"].get(provider, [])) else ""


def in_use(provider: str) -> str:
    """The account new chats use."""
    return _in_use(_load(), provider)


def exists(provider: str, ident: str) -> bool:
    return not ident or any(row["id"] == ident for row in _load()["more"].get(provider, []))


def name(provider: str, ident: str | None = None) -> str:
    """What its owner calls an account ("" when there is only one, which needs no name)."""
    data, ident = _load(), current(provider) if ident is None else ident
    rows = data["more"].get(provider, [])
    if ident:
        return next((row["name"] for row in rows if row["id"] == ident), str((data["gone"].get(ident) or "a removed account")))
    return str(data["first"].get(provider) or "Main account") if rows else ""


def add(provider: str, called) -> dict:
    with _lock:
        data, called = _load(), _name(called)
        rows = data["more"].setdefault(_known(provider), [])
        if len(rows) + 1 >= MOST:
            raise ValueError(f"{MOST} accounts of one AI is the most JARVIS keeps.")
        _free(provider, called)
        row = {"id": _rand.token_hex(4), "name": called, "at": time.time()}
        rows.append(row)
        if provider in FOLDERS:
            folder(provider, row["id"]).mkdir(parents=True, exist_ok=True, mode=0o700)
            if not only_mine(_dir / "ai-accounts"):          # (a sign-in is kept there: nobody else on this computer may read it)
                shutil.rmtree(folder(provider, row["id"]), ignore_errors=True)
                raise ValueError("JARVIS could not make that account's folder private to you on this computer, so it was not added.")
        _store(data)
        return {"id": row["id"], "name": called}


def _free(provider: str, called: str, but: str | None = None) -> None:
    if any(row["name"].lower() == called.lower() and row["id"] != but for row in listing(provider)):
        raise ValueError(f"There is already an account called {called}. Give this one another name.")


def rename(provider: str, ident: str, called) -> dict:
    with _lock:
        data, called = _load(), _name(called)
        _free(_known(provider), called, ident)
        if ident:
            row = next((row for row in data["more"].get(provider, []) if row["id"] == ident), None)
            if not row:
                raise ValueError("That account is not here any more.")
            row["name"] = called
        else:
            data["first"][provider] = called
        _store(data)
        return {"id": ident, "name": called}


def use(provider: str, ident: str) -> dict:
    """The account new chats use from now on. Chats that are there already keep theirs."""
    with _lock:
        if not exists(_known(provider), ident):
            raise ValueError("That account is not here any more.")
        data = _load()
        data["in_use"][provider] = ident
        _store(data)
    return {"id": ident, "name": name(provider, ident)}


def remove(provider: str, ident: str) -> dict:
    """Forget an added account and what its tool kept for it here. (Signed out first: jcc/accounts.py.) The first account
    cannot be removed: it is the tool's own, used outside JARVIS too."""
    with _lock:
        if not ident:
            raise ValueError("The first account cannot be removed. You can sign out of it.")
        data = _load()
        row = next((row for row in data["more"].get(_known(provider), []) if row["id"] == ident), None)
        if not row:
            raise ValueError("That account is not here any more.")
        if provider in FOLDERS:
            place, top = folder(provider, ident), (_dir / "ai-accounts" / provider).resolve()
            if place.is_symlink() or place.exists() and place.resolve().parent != top:      # (only ever a folder JARVIS made itself)
                raise ValueError("That account's folder is not where JARVIS made it, so nothing was removed.")
            if place.exists():
                shutil.rmtree(place, ignore_errors=True)
                if place.exists():
                    raise ValueError("Its folder is in use, so it was not removed. Close its chats and try again.")
        data["more"][provider].remove(row)
        data["gone"][ident] = row["name"]
        if data["in_use"].get(provider) == ident:
            data["in_use"][provider] = ""
        _store(data)
    return {"removed": True, "name": row["name"]}


# ---------------------------------------------------------------------- which one counts now
def current(provider: str) -> str:
    """The account of this AI that counts at this moment ("" is the first one)."""
    given = getattr(_here, "accounts", None)
    if given and provider in given:
        return given[provider]
    return in_use(provider) if _only is None else _only.get(provider, "")


def snapshot() -> dict[str, str]:
    """The accounts that count now, for each AI that has several. {} when none has."""
    return {provider: current(provider) for provider in dict.fromkeys([*with_several(), *(getattr(_here, "accounts", None) or {}), *(_only or {})])}


def clean(accounts) -> dict[str, str]:
    """Accounts as they were written down with a chat or a job: only what is one."""
    if isinstance(accounts, list):
        accounts = dict(row.split(":", 1) for row in accounts if isinstance(row, str) and ":" in row)
    return {str(provider): str(ident) for provider, ident in (accounts.items() if isinstance(accounts, dict) else ())
            if provider in RULES and (ident == "" or IDENT.fullmatch(str(ident)))}


def written(accounts: dict[str, str]) -> list[str]:
    """Accounts as a note keeps them: ["claude:1a2b3c4d", "groq:"]."""
    return [f"{provider}:{ident}" for provider, ident in accounts.items()]


@contextlib.contextmanager
def within(accounts):
    """On this thread, these accounts count ({provider: account}), over the ones that counted before."""
    before = getattr(_here, "accounts", None)
    _here.accounts = {**(before or {}), **clean(accounts)}
    try:
        yield
    finally:
        _here.accounts = before


def keep(target):
    """The same work for another thread, with the accounts that count on this one."""
    held = getattr(_here, "accounts", None)

    def run(*args, **more):
        with within(held or {}):
            return target(*args, **more)
    return run if held else target


def only(accounts) -> None:
    """In this whole process these accounts count (a coding job keeps the ones it was started with)."""
    global _only
    _only = None if accounts is None else clean(accounts)


def of_job(accounts) -> dict[str, str]:
    """The accounts of a job, as they were written down with it. One from before an AI had several: the first account."""
    return {**dict.fromkeys(with_several(), ""), **clean(accounts)}


def of_chat(chat: dict) -> dict[str, str]:
    """The accounts a chat uses, for each AI that has several: the ones written down with it. A chat from before an AI had
    several stays with the first account; a new chat takes the ones in use."""
    held = clean(chat.get("accounts"))
    return {provider: held.get(provider, "" if chat.get("messages") else current(provider)) for provider in dict.fromkeys([*with_several(), *held])}


# ---------------------------------------------------------------------- what follows from it
def folder(provider: str, ident: str) -> Path:
    if provider not in FOLDERS or not IDENT.fullmatch(ident) or not _dir:
        raise ValueError("That is not an account JARVIS keeps.")
    return _dir / "ai-accounts" / provider / ident


def environ() -> dict[str, str]:
    """What tells Claude Code and Codex which account to use now. {} for the first accounts: nothing is changed for them."""
    return {setting: str(folder(provider, ident)) for provider, setting in FOLDERS.items() if (ident := current(provider))}


def tool_env(provider: str) -> dict[str, str] | None:
    """The whole environment for the tool's own sign-in commands, or None (this program's own) for the first account."""
    ident = current(provider)
    if not ident:
        return None
    return {**{k: v for k, v in os.environ.items() if k.upper() not in OTHER_SIGN_INS}, FOLDERS[provider]: str(folder(provider, ident))}


def codex_home() -> Path:
    ident = current("codex")
    return folder("codex", ident) if ident else Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def mark(provider: str) -> str:
    """What sets the account's own things apart from the first one's, in names and lists: "" or "@1a2b3c4d"."""
    ident = current("codex" if provider == "chatgpt" else provider)
    return "@" + ident if ident else ""


def key_name(provider: str, usual: str) -> str:
    """The name the account's key has in the system's key store."""
    ident = current(provider)
    return f"ai-{provider}--{ident}" if ident else usual


def quota_file(state_dir, provider: str) -> Path:
    return Path(state_dir) / f"quota-{provider}{mark(provider)}.json"


_SCOPE = re.compile(r"((?:api:)?([^:@]+))(?:@([0-9a-f]{8}))?(:.*)?", re.S)


def scoped(scope: str) -> str:
    """The name a limit is noted under, with the account that counts now: "claude:opus" -> "claude@1a2b3c4d:opus"."""
    parts = _SCOPE.fullmatch(scope)
    return scope if not parts or parts[3] else parts[1] + mark(parts[2]) + (parts[4] or "")


def of_now(noted: dict[str, float]) -> dict[str, float]:
    """Of the limits noted for every account, the ones of the accounts that count now, under their plain names."""
    out, marks = {}, {}
    for scope, until in noted.items():
        parts = _SCOPE.fullmatch(scope)
        if not parts:
            continue
        if parts[2] not in marks:
            marks[parts[2]] = mark(parts[2])[1:]
        if (parts[3] or "") == marks[parts[2]]:
            out[parts[1] + (parts[4] or "")] = until
    return out
