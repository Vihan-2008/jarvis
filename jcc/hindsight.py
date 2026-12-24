"""Hindsight memory (hindsight.ai): a memory server the owner runs themselves, or Hindsight Cloud.

When it is connected, JARVIS saves what the owner asks it to remember, and a short record of each finished exchange, into the
owner's memory bank there, and can search that memory when it answers. Other AI apps the owner connects to the same bank
(Claude Code, Codex...) share it, so what one learns the others can find.

Nothing is configured in the code: each user gives their own server's address, key and bank in Settings, Chats & memory. The key
lives in the system's key store (secrets.py), never in a file. What is sent passes the redaction filter first; a chat marked
private, or one that has read outside content (careful mode), is never saved.

Saving happens in the background, one exchange at a time, so a slow or switched-off server never holds up an answer.
"""
from __future__ import annotations

import ipaddress
import json
import queue
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from urllib.parse import quote, urlparse

from jcc import secrets
from jcc.redact import redact
from jcc.vault import atomic_write, read_json

KEY = "hindsight"
SENT, FORGET = "hindsight-chats.json", "hindsight-forget.json"      # which memory came from which chat; which are to be deleted on the server
SETTINGS = "hindsight.json"
STATUS = "hindsight-status.json"
DEFAULT_BANK = "jarvis"
BANK = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
TIMEOUT = 8                      # seconds for a check or a save
RECALL_TIMEOUT = 6               # a search the assistant waits on
MAX_SAVE = 6000                  # characters of one saved exchange
_PRIVATE_SUFFIXES = (".ts.net", ".local", ".lan", ".home.arpa", ".internal")


def settings(cfg) -> dict:
    saved = read_json(cfg.state_dir / SETTINGS, {})
    saved = saved if isinstance(saved, dict) else {}
    return {"endpoint": str(saved.get("endpoint") or ""), "bank": str(saved.get("bank") or DEFAULT_BANK),
            "save_chats": saved.get("save_chats") is not False, "recall": saved.get("recall") is not False,
            "enabled": bool(saved.get("enabled") and saved.get("endpoint"))}


def connected(cfg) -> bool:
    return settings(cfg)["enabled"]


def _private_host(host: str) -> bool:
    """A loopback, home-network or Tailscale address, where plain http does not cross the internet."""
    host = host.lower().strip("[]")
    if host == "localhost" or host.endswith(_PRIVATE_SUFFIXES) or "." not in host and ":" not in host:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address in ipaddress.ip_network("100.64.0.0/10")


def normalise(endpoint: str) -> str:
    """The server's base address, checked: http(s), no name or password in it, and https whenever it leaves home."""
    text = str(endpoint or "").strip().rstrip("/")
    if text and "://" not in text:
        text = "http://" + text
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("That address does not look right. It should start with http:// or https://." if text else
                         "Type your Hindsight server address first.")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Leave names and passwords out of the address. Put the key in the API key box.")
    if parsed.scheme == "http" and not _private_host(parsed.hostname):
        raise ValueError("For safety, JARVIS only uses http:// on your own network or Tailscale. Use an https:// address.")
    path = parsed.path.rstrip("/")
    for tail in ("/mcp", "/v1/default"):            # (a pasted MCP or API address: the base is what is wanted)
        if path.endswith(tail):
            path = path[: -len(tail)]
    return f"{parsed.scheme}://{parsed.netloc}{path}"


def _bank(bank: str) -> str:
    bank = str(bank or "").strip() or DEFAULT_BANK
    if not BANK.fullmatch(bank):
        raise ValueError("Bank names use letters, numbers, dots, hyphens and underscores, up to 64 characters.")
    return bank


class Missing(ValueError):
    """The server answered 404: the bank (or the whole API) is not there."""


def _request(endpoint: str, key: str | None, method: str, path: str, body=None, timeout: float = TIMEOUT, opener=None):
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(endpoint + path, data=data, method=method, headers=headers)
    try:
        with (opener or urllib.request.urlopen)(request, timeout=timeout) as response:
            raw = response.read(2_000_001)
    except urllib.error.HTTPError as problem:
        if problem.code in (401, 403):
            raise ValueError("The server did not accept the API key. Check the key and try again." if key else
                             "This server needs an API key. Paste it and try again.") from None
        if problem.code == 404:
            raise Missing("That address answered, but not like a Hindsight server. Check the address and port.") from None
        if problem.code >= 500:
            raise ValueError("The Hindsight server reported a problem. Try again, or check the server.") from None
        raise ValueError(f"The Hindsight server refused the request ({problem.code}).") from None
    except (TimeoutError, socket.timeout):
        raise ValueError("The Hindsight server took too long to answer. Try again in a moment.") from None
    except ssl.SSLError:
        raise ValueError("Could not make a secure connection to the server. Check its certificate.") from None
    except (urllib.error.URLError, OSError) as problem:
        if isinstance(getattr(problem, "reason", None), (TimeoutError, socket.timeout)):
            raise ValueError("The Hindsight server took too long to answer. Try again in a moment.") from None
        if isinstance(getattr(problem, "reason", None), ssl.SSLError):
            raise ValueError("Could not make a secure connection to the server. Check its certificate.") from None
        raise ValueError("Could not reach the Hindsight server. Check the address and that the server is running.") from None
    if len(raw) > 2_000_000:
        raise ValueError("The memory server's reply was too long.")
    try:
        return json.loads(raw or b"{}")
    except ValueError:
        raise ValueError("That address answered, but not like a Hindsight server.") from None


def _bank_path(bank: str) -> str:
    return "/v1/default/banks/" + quote(bank, safe="")


def _probe(endpoint: str, key: str | None, bank: str, create: bool = False, opener=None) -> str:
    """Really ask the server: the key is accepted and the bank can be read (made first, when `create`). Returns a short status line."""
    got = _request(endpoint, key, "GET", "/v1/default/banks?limit=1", opener=opener)
    if not isinstance(got, dict) or "banks" not in got:
        raise ValueError("That address answered, but not like a Hindsight server. Check the address and port.")
    try:
        stats = _request(endpoint, key, "GET", _bank_path(bank) + "/stats", opener=opener)
    except Missing:
        if not create:
            raise ValueError(f"The memory bank “{bank}” is not on the server any more. Connect again to make it.") from None
        _request(endpoint, key, "PUT", _bank_path(bank), {"name": bank}, opener=opener)
        stats = {}
    count = stats.get("total_nodes") if isinstance(stats, dict) else None
    return f"Connected to the bank “{bank}”" + (f", {count} memories" if isinstance(count, int) and count else "")


def configure(cfg, endpoint: str, key: str, bank: str = DEFAULT_BANK, save_chats: bool = True, recall: bool = True, opener=None) -> dict:
    """Check the server with this key, then save the settings (and the key, in the key store). Nothing is saved if the check fails."""
    endpoint, bank, key = normalise(endpoint), _bank(bank), str(key or "").strip() or None
    before = settings(cfg)
    if key is None and before["endpoint"] and secrets.get(KEY):
        # An empty key box keeps the saved key, but only for the same server: a key is never sent to a new place unasked.
        if urlparse(before["endpoint"]).netloc != urlparse(endpoint).netloc:
            raise ValueError("Type the API key again for the new address.")
        key = secrets.get(KEY)
    if key and (len(key) > 400 or any(ch.isspace() for ch in key)):
        raise ValueError("That does not look like a key: paste it again without spaces.")
    status = _probe(endpoint, key, bank, create=True, opener=opener)
    if key:
        secrets.store(KEY, key)
    else:
        secrets.delete(KEY)
    atomic_write(cfg.state_dir / SETTINGS, json.dumps({"endpoint": endpoint, "bank": bank, "save_chats": bool(save_chats),
                                                        "recall": bool(recall), "enabled": True}))
    _note(cfg, "ok", status)
    return {**settings(cfg), "status": status}


def options(cfg, save_chats=None, recall=None) -> dict:
    """Change the two switches without touching the connection."""
    current = settings(cfg)
    if not current["endpoint"]:
        raise ValueError("Connect a Hindsight server first.")
    saved = read_json(cfg.state_dir / SETTINGS, {})
    if save_chats is not None:
        saved["save_chats"] = bool(save_chats)
    if recall is not None:
        saved["recall"] = bool(recall)
    atomic_write(cfg.state_dir / SETTINGS, json.dumps(saved))
    return settings(cfg)


def disconnect(cfg) -> None:
    """Forget the address and the key on this computer. The memories on the server stay where they are."""
    secrets.delete(KEY)
    for name in (SETTINGS, STATUS):
        try:
            (cfg.state_dir / name).unlink()
        except OSError:
            pass


def _note(cfg, state: str, status: str) -> None:
    try:
        atomic_write(cfg.state_dir / STATUS, json.dumps({"state": state, "status": status[:200], "at": time.time()}))
    except OSError:
        pass


def last_status(cfg) -> dict:
    seen = read_json(cfg.state_dir / STATUS, {})
    return seen if isinstance(seen, dict) else {}


def check(cfg, opener=None) -> dict:
    current = settings(cfg)
    if not current["enabled"]:
        return {"ok": False, "status": "Not connected."}
    try:
        status = _probe(current["endpoint"], secrets.get(KEY), current["bank"], opener=opener)
    except ValueError as problem:
        _note(cfg, "problem", str(problem))
        return {"ok": False, "status": str(problem)[:200]}
    _note(cfg, "ok", status)
    return {"ok": True, "status": status}


def recall(cfg, query: str, limit: int = 8, opener=None) -> str:
    """What the owner's memory holds about this, as short lines (most relevant first)."""
    current = settings(cfg)
    if not current["enabled"]:
        raise ValueError("Hindsight memory is not connected. It can be connected in Settings, Chats & memory.")
    query = " ".join(redact(str(query or "")).split())[:500]
    if len(query) < 2:
        raise ValueError("Say what to look for in your memory.")
    got = _request(current["endpoint"], secrets.get(KEY), "POST", _bank_path(current["bank"]) + "/memories/recall",
                   {"query": query, "max_tokens": 2048}, timeout=RECALL_TIMEOUT, opener=opener)
    rows = got.get("results") if isinstance(got, dict) else None
    lines = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        text = " ".join(str(row.get("text") or row.get("content") or "").split())
        if not text:
            continue
        when = str(row.get("occurred_start") or row.get("mentioned_at") or "")[:10]
        lines.append("- " + (f"({when}) " if when else "") + text[:400])
        if len(lines) >= limit:
            break
    return "\n".join(lines)


# ------------------------------------------------------------------ saving, in the background
_queue: queue.Queue = queue.Queue(maxsize=200)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()
_ledger, _tell_again = threading.RLock(), 0.0


def _send(cfg, content: str, context: str, tags: list[str], opener=None, chat: str = "") -> None:
    current = settings(cfg)
    if not current["enabled"]:
        return
    from jcc.chats import erased
    if chat and erased(cfg, chat):
        return
    item = {"content": content, "context": context, "timestamp": datetime.now(timezone.utc).isoformat(), "tags": tags}
    if chat:
        # Under a number of its own, so that it can be deleted there when its chat is deleted here. (One for each memory:
        # the server replaces what it has under a number that comes again.)
        item["document_id"] = f"jarvis-{chat}-{uuid.uuid4().hex[:12]}"
        with _ledger:
            rows = _table(cfg, SENT)
            atomic_write(cfg.state_dir / SENT, json.dumps({**rows, chat: [*rows.get(chat, []), item["document_id"]]}))
    _request(current["endpoint"], secrets.get(KEY), "POST", _bank_path(current["bank"]) + "/memories",
             {"items": [item], "async": True}, opener=opener)


def _run() -> None:
    while True:
        cfg, content, context, tags, chat = _queue.get()
        try:
            _send(cfg, content, context, tags, chat=chat)
            _note(cfg, "ok", "Last saved " + time.strftime("%H:%M"))
        except Exception as problem:  # noqa: BLE001 - a memory server that is away must never break JARVIS
            _note(cfg, "problem", "Saving failed: " + str(problem)[:150])
        finally:
            _queue.task_done()


def _table(cfg, name: str) -> dict:
    found = read_json(cfg.state_dir / name, {})
    return found if isinstance(found, dict) else {}


def forget_chats(cfg, chats) -> None:
    """The memories saved from these chats are to be deleted on the server. Told by `send_forgets`, again until it has heard."""
    with _ledger:
        rows = _table(cfg, SENT)
        gone = [one for chat in chats for one in rows.get(chat, [])]
        if not gone:
            return
        waiting = _table(cfg, FORGET).get("documents") or []
        atomic_write(cfg.state_dir / FORGET, json.dumps({"documents": list(dict.fromkeys([*waiting, *gone]))}))
        atomic_write(cfg.state_dir / SENT, json.dumps({chat: ids for chat, ids in rows.items() if chat not in chats}))


def send_forgets(cfg, opener=None, clock=time.monotonic) -> int:
    """Delete on the server what is waiting to be deleted. Returns how many are still waiting."""
    global _tell_again
    waiting = _table(cfg, FORGET).get("documents") or []
    if not waiting or clock() < _tell_again or not connected(cfg):
        return len(waiting)
    current, done = settings(cfg), []
    for ident in waiting:
        try:
            _request(current["endpoint"], secrets.get(KEY), "DELETE", _bank_path(current["bank"]) + "/documents/" + quote(ident, safe=""), opener=opener)
        except Missing:
            pass                                  # (it is not there: that is what was wanted)
        except ValueError as problem:
            _note(cfg, "problem", "Deleting a memory failed: " + str(problem)[:150])
            _tell_again = clock() + 600
            break
        done.append(ident)
    with _ledger:
        left = [one for one in _table(cfg, FORGET).get("documents") or [] if one not in done]
        atomic_write(cfg.state_dir / FORGET, json.dumps({"documents": left}))
    return len(left)


def retain(cfg, content: str, context: str = "conversation", tags: list[str] | None = None, chat: str = "") -> bool:
    """Queue one memory to be saved. False when Hindsight is not connected or the text is empty. Never blocks."""
    global _worker
    if not connected(cfg):
        return False
    content = redact(str(content or "")).strip()[:MAX_SAVE]
    if len(content) < 3:
        return False
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="hindsight-save", daemon=True)
            _worker.start()
    try:
        _queue.put_nowait((cfg, content, context, ["source:jarvis", *(tags or [])], chat))
    except queue.Full:
        return False
    return True


def save_exchange(cfg, user_text: str, answer: str, private: bool = False, careful: bool = False, chat: str = "") -> bool:
    """A finished exchange, when the owner has saving switched on. A private chat, or one that read outside content, is never saved."""
    if private or careful or not settings(cfg)["save_chats"]:
        return False
    user_text, answer = " ".join(str(user_text or "").split()), " ".join(str(answer or "").split())
    if len(user_text) < 3 or not answer:
        return False
    return retain(cfg, f"The user said to JARVIS: {user_text[:2500]}\nJARVIS answered: {answer[:3000]}", "conversation with JARVIS", chat=chat)
