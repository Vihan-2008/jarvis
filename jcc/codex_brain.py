"""ChatGPT as JARVIS's brain, through Codex: for an owner who signs in with a ChatGPT account (the free plan included)
instead of paying for an API key.

Codex is OpenAI's own program, and it holds the ChatGPT sign-in (jcc/accounts.py starts it, JARVIS never sees a token).
For each request JARVIS runs `codex exec` once, as a talker and not as a coder:
- with JARVIS's own instructions in place of Codex's coding ones (model_instructions_file), so it behaves as the assistant
  and each request costs far fewer tokens;
- with JARVIS's tools (the same helper Claude Code and the stand-ins use, jcc/voice_tools.py), and nothing else: no shell,
  no file editing (read-only sandbox, shell tool off), no apps, plugins, browser, computer use, memories or images of its own.
  Each of JARVIS's tools checks itself at the safety gate (jcc/policy.py), exactly as with Claude;
- with web search, as Claude has;
- without the owner's own Codex settings (--ignore-user-config) and without keeping a copy of the talk (--ephemeral).
Its events are turned into the same stream Claude Code sends, so the rest of the assistant does not care which brain is at
work. Codex starts afresh for each request, so the session keeps a short record of the talk and hands it back each time.

That was all of it until 0.1.53, and by voice it was slow: every sentence paid for starting Codex and the tools helper
again and for reading the whole instructions afresh, and nothing could be said until the answer was complete (about seven
seconds before the first word, against under one for Claude). So a conversation now keeps one Codex open instead
(`codex app-server`, the same program its own desktop app talks to): started while the owner is still speaking, it
remembers the talk itself, keeps the tools helper running, and sends each answer word by word, so JARVIS starts speaking
at once. The same limits hold (see server_command). That way of running Codex cannot be told to leave the
owner's own Codex settings out, so each tool server named there is switched off for it by name, and before a word is
asked JARVIS has Codex list the tools it holds: if any are not JARVIS's own, the conversation is not kept open and each
request runs the old way, where those settings are ignored outright. The old way is also what happens whenever the
open one cannot be started or stops.
"""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jcc import aimark
from jcc.config import ROOT
from jcc.redact import redact
from jcc.vault import atomic_write

KEY = "chatgpt"                   # its name among the brains: ("api", "chatgpt", <model>)
NAME = "ChatGPT"
DEFAULT = "default"               # the model the owner's ChatGPT plan gives Codex (no -m)
QUIET = 300                       # Codex silent this long (no tool of JARVIS's at work) is stuck: it is stopped
TOOL_QUIET = 900                  # ...and this long while one of JARVIS's tools is at work (it may be asking the owner)
LONGEST = 3600                    # one request, at most: a request of many steps is not cut off half-way
LOOK = 2.0                        # how often the watch looks
STARTING = 30.0                   # how long the Codex that is kept open may take to be ready, before the old way is used instead
RECORD = 9000                      # characters of this talk handed back with each request when no Codex is kept open
REMEMBERED = 40                   # exchanges of this talk handed back with each request (a spoken talk is many short ones)
# Codex's own abilities that a talker does not need.
OFF = ("shell_tool", "unified_exec", "apps", "browser_use", "browser_use_external", "computer_use", "in_app_browser", "plugins", "memories",
       "image_generation", "multi_agent", "multi_agent_v2", "hooks", "goals", "skill_search", "tool_suggest", "remote_plugin")
# What Codex adds to every request that a talker never uses: the list of the owner's coding skills, the notes on working
# with other agents, the folder's AGENTS.md, and tools for plans, pictures and waiting. About 6,800 tokens each time. The
# namespaces line has JARVIS's tools called straight away; without it the model writes a small program to call one, and
# spends a round finding it first. These are only for saving: a Codex that does not know one refuses to run at all, so
# each is tried on the Codex that is here before it is used (see lean).
LEAN = ("skills.include_instructions=false", "project_doc_max_bytes=0", "include_collaboration_mode_instructions=false", "agents.enabled=false",
        'features.code_mode.direct_only_tool_namespaces=["mcp__SERVER"]', "features.view_image=false", "features.sleep_tool=false",
        "tools.update_plan.enabled=false", "tools.experimental_request_user_input.enabled=false")
PASSED = ("JCC_VOICE_PORT", "JCC_VOICE_KEY", "JCC_VOICE_SESSION", "JCC_VOICE_STATE", "JCC_VOICE_PC", "PYTHONPATH", "PYTHONIOENCODING")


def _event(event: dict) -> dict:
    return {"type": "stream_event", "event": event}


def _toml(value) -> str:
    """A value for `codex -c key=value`: TOML, which for strings and lists of strings is the same as JSON."""
    return json.dumps(value)


_lean: dict[tuple, tuple[str, ...]] = {}      # (the program, its date and size) -> the LEAN settings it knows
_lean_untried: dict[tuple, float] = {}        # ...and when trying them did not work: left alone for ten minutes
_lean_lock = threading.Lock()


def _takes(exe: str, settings) -> bool:
    """Does this Codex accept these settings? (`features list` reads them and stops: nothing is asked of ChatGPT.)"""
    from jcc.jobs import scrub_env
    argv = [exe, "features", "list"]
    for setting in settings:
        argv += ["-c", setting]
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, env=scrub_env(dict(os.environ)),
                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0).returncode == 0


def lean(exe: str, server: str = "jarvis", skip: tuple = ()) -> list[str]:
    """The LEAN settings this Codex knows, as `-c` settings. Tried once for each version of the program (under a second),
    and again after it is updated. When they cannot be tried, none is used: ChatGPT then costs more, and works as before.

    server: the tool server whose tools are called straight away. skip: the start of any setting that is not wanted."""
    try:
        there = os.stat(exe)
    except OSError:
        return []
    key = (exe, there.st_mtime_ns, there.st_size)
    with _lean_lock:
        if key not in _lean:
            if time.monotonic() - _lean_untried.get(key, -600.0) < 600:
                return []
            try:
                known = LEAN
                if not _takes(exe, LEAN):              # (one it does not know: each is tried by itself, a few at a time)
                    with ThreadPoolExecutor(4) as pool:
                        known = tuple(setting for setting, good in zip(LEAN, pool.map(lambda one: _takes(exe, (one,)), LEAN)) if good)
            except (OSError, subprocess.SubprocessError):
                _lean_untried[key] = time.monotonic()
                return []
            _lean[key] = known
        known = _lean[key]
    argv = []
    for setting in known:
        if not setting.startswith(tuple(skip)):
            argv += ["-c", setting.replace("SERVER", server)]
    return argv


def command(exe: str, instructions: Path, work: Path, model: str = DEFAULT, python: str | None = None, effort: str = "") -> list[str]:
    """The `codex exec` command for one request (the request itself goes in on stdin).

    effort: how hard the model thinks first ("low" for something said out loud, where a second of silence is felt)."""
    argv = [exe, "exec", "--json", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check", "-s", "read-only", "-C", str(work)]
    argv += _settings(python, instructions) + lean(exe)
    if effort:
        argv += ["-c", "model_reasoning_effort=" + _toml(effort)]
    if model and model != DEFAULT:
        argv += ["-m", model]
    return argv + ["-"]


def _settings(python: str | None = None, instructions: Path | None = None) -> list[str]:
    """What makes Codex a talker with JARVIS's tools and nothing of its own, as `-c` settings: the same for a Codex run
    once for a request and for one kept open."""
    python, argv = python or _python(), []
    for feature in OFF:
        argv += ["-c", f"features.{feature}=false"]
    argv += ["-c", 'web_search="live"', "-c", 'approval_policy="never"',
             "-c", "include_permissions_instructions=false", "-c", "include_environment_context=false"]
    if instructions is not None:
        argv += ["-c", "model_instructions_file=" + _toml(str(instructions))]
    argv += ["-c", "mcp_servers.jarvis.command=" + _toml(python),
             "-c", "mcp_servers.jarvis.args=" + _toml(["-m", "jcc.voice_tools"]),
             "-c", "mcp_servers.jarvis.cwd=" + _toml(str(ROOT)),
             # The tools helper's key reaches it through the environment, never on a command line other programs can read.
             "-c", "mcp_servers.jarvis.env_vars=" + _toml(list(PASSED)),
             "-c", "mcp_servers.jarvis.startup_timeout_sec=30",
             # (a tool can take as long as the service lets it, 200 s for online accounts: Codex's own limit is shorter)
             "-c", "mcp_servers.jarvis.tool_timeout_sec=210",
             "-c", 'mcp_servers.jarvis.default_tools_approval_mode="approve"']
    return argv


def own_servers(home: Path | None = None) -> list[str] | None:
    """The tool servers named in the owner's own Codex settings (not JARVIS's). None when they cannot be read or one has
    a name that cannot be switched off from a command line: then no Codex is kept open."""
    from jcc import profiles
    home = home or profiles.codex_home()
    path = home / "config.toml"
    if not path.exists():
        return []
    try:
        import tomllib
        named = tomllib.loads(path.read_text("utf-8")).get("mcp_servers") or {}
    except (OSError, ValueError, ImportError):
        return None
    if not isinstance(named, dict) or any(not re.fullmatch(r"[A-Za-z0-9_\-]{1,80}", str(name)) for name in named):
        return None
    return [str(name) for name in named if name != "jarvis"]


def elsewhere(home: Path | None = None) -> bool:
    """Do the owner's own Codex settings send its requests to another address than ChatGPT's (a company's own service)?"""
    from jcc import profiles
    try:
        return bool(re.search(r"^\s*[\w.\"-]*base_url\s*=", ((home or profiles.codex_home()) / "config.toml").read_text("utf-8"), re.M)) or bool(os.environ.get("OPENAI_BASE_URL"))
    except (OSError, ValueError):
        return bool(os.environ.get("OPENAI_BASE_URL"))


def server_command(exe: str, others: list[str], python: str | None = None) -> list[str]:
    """The command for a Codex that is kept open for one conversation: the same limits as `command`, with each of the
    owner's own tool servers switched off by name (this way of running Codex has no "leave my settings out")."""
    argv = [exe, "app-server"] + _settings(python) + lean(exe)
    for name in others:
        argv += ["-c", f"mcp_servers.{name}.enabled=false"]
    return argv


def _python() -> str:
    python = Path(sys.executable)
    return str(python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python)


def available(cfg) -> bool:
    """Is Codex here and signed in with a ChatGPT account? (Read from jcc/accounts.py, which asks Codex at most every few minutes.)"""
    from jcc import accounts
    return accounts.chatgpt_ready(cfg)


class CodexSession:
    """One conversation with ChatGPT through Codex. Looks like a Claude Code session to the assistant."""

    engine = "codex"

    def __init__(self, cfg, model: str, system: str, ident: str, port: int, key: str, pc_control: bool, exe: str | None = None,
                 popen=subprocess.Popen, live: bool | None = None):
        from jcc.agents import resolve_command
        self.cfg, self.model, self.id, self.popen = cfg, model or DEFAULT, ident, popen
        self.exe = exe or resolve_command("codex")
        if not self.exe:
            raise ValueError("ChatGPT cannot answer yet: Codex is not installed. (Codex is the free app JARVIS reaches ChatGPT through.) Install it in Settings, AI models & accounts.")
        self.work = cfg.state_dir / "assistant"
        self.work.mkdir(parents=True, exist_ok=True)
        self.instructions = self.work / f"codex-{ident}.md"
        atomic_write(self.instructions, system)
        from jcc.jobs import scrub_env
        # (No keys of the owner's pass to Codex: it answers with the ChatGPT sign-in only, never an API key it finds lying about.)
        self.env = {**aimark.surroundings(scrub_env(dict(os.environ))), "PYTHONPATH": str(ROOT), "JCC_VOICE_PORT": str(port), "JCC_VOICE_KEY": key, "JCC_VOICE_SESSION": ident,
                    "JCC_VOICE_STATE": str(cfg.state_dir), "JCC_VOICE_PC": "1" if pc_control else "0", "PYTHONIOENCODING": "utf-8"}
        self.talk: list[tuple] = []     # (asked, answered, the tools used for it)
        # The request in its owner's own words, without what is sent around it; and what was said in the chat before this
        # session took it up, for a Codex that has to be started again (set by the assistant).
        self.words, self.earlier = "", ""
        self.proc = None
        self.closed, self.lock = False, threading.Lock()
        self.turns, self.used, self.signature, self.key = 0, time.time(), None, KEY + ":" + self.model
        # The Codex kept open for this conversation (see the top of this file): started now, so it is ready by the time
        # the request is. None: there is none (a stand-in for Codex in a test, or it could not be had), so each request
        # runs Codex once, the old way. `live`: True to keep one open, False not to; by itself, only with the real thing.
        self.system, self.open, self.told = system, None, 0
        if popen is subprocess.Popen if live is None else live:
            self.open = _Open(self)

    def alive(self) -> bool:
        return not self.closed

    def fit(self) -> bool:
        """Started ahead and not used yet: is the Codex it keeps open still there (or still starting)? If not, a new one is
        quicker than this one, which would run Codex anew for every request."""
        kept = self.open
        return kept is None or kept.state != "failed" and (kept.proc is None or kept.proc.poll() is None)

    def _asked(self, prompt: str, since: int = 0) -> str:
        """The request, after a short record of the talk so far (Codex starts afresh each time). since: how many of the
        exchanges the Codex that is asked already knows."""
        if not self.talk[since:]:
            return prompt
        from jcc.chats import clip
        lines, room = [], RECORD
        for asked, answered, *did in reversed(self.talk[since:]):
            row = ["User: " + clip(" ".join(asked.split()), 1500)]
            if did and did[0]:
                row.append("(Tools you used: " + did[0][:400] + ")")
            row.append("You: " + clip(" ".join(answered.split()), 1500))
            room -= sum(len(line) for line in row)
            if room < 0 and lines:
                break
            lines = row + lines
        if not since and self.earlier:
            lines.insert(0, clip(self.earlier, 5000))
        return "Earlier in this conversation (for context; already answered):\n" + "\n".join(lines) + "\n\nNow:\n" + prompt

    def events(self, prompt: str) -> Iterator[dict]:
        self.turns, self.used = self.turns + 1, time.time()
        out_loud = bool(re.search(r"^\[(?:spoken|heard)\] ", prompt, re.M))     # (context may come before the request itself)
        kept = self.open
        if kept is not None and kept.ready():
            began = False
            for event in self._kept(kept, prompt, out_loud):
                if event is None:                       # it stopped before a word of this answer: the old way answers instead
                    break
                began = True
                yield event
            else:
                return
            self.open = None
            kept.close()
            if began or self.closed:
                return
        elif kept is not None:
            self.open = None
            kept.close()
        yield from self._once(prompt, out_loud)

    def _kept(self, kept: "_Open", prompt: str, out_loud: bool) -> Iterator[dict | None]:
        """One request to the Codex that is kept open, as the stream Claude Code sends. Yields None, once and before
        anything else, if that Codex is gone and nothing of this answer has been given."""
        # (what it does not know of the talk so far goes with the request: only after it had to be started again)
        try:
            kept.send("turn/start", {"threadId": kept.thread, "input": [{"type": "text", "text": self._asked(prompt, kept.knows), "text_elements": []}],
                                     "effort": "low" if out_loud else "medium"})
        except (OSError, ValueError):
            yield None
            return
        heard, tools, finished, stalled = [time.monotonic()], [0], threading.Event(), []
        began = heard[0]

        def watch():
            while not finished.wait(LOOK):
                now = time.monotonic()
                if now - began > LONGEST or now - heard[0] > (TOOL_QUIET if tools[0] > 0 else QUIET):
                    stalled.append(now - began > LONGEST)
                    kept.close()
                    return

        threading.Thread(target=watch, daemon=True, name="codex-watch").start()
        said, problem, usage, status, index, used, given, streamed, last = "", "", {}, "", 0, [], False, set(), ""
        try:
            while True:
                message = kept.inbox.get()
                if message is None:
                    break
                heard[0] = time.monotonic()
                method, params = message.get("method"), message.get("params") if isinstance(message.get("params"), dict) else {}
                if "id" in message and method:          # Codex asks its client something: nothing here is the client's to grant
                    kept.refuse(message["id"])
                    continue
                if params.get("threadId") not in (None, kept.thread):
                    continue
                item = params.get("item") if isinstance(params.get("item"), dict) else {}
                what = item.get("type")
                if what == "mcpToolCall" and method in ("item/started", "item/completed"):
                    tools[0] = max(0, tools[0] + (1 if method == "item/started" else -1))
                if method == "item/agentMessage/delta" and params.get("delta"):
                    ident = str(params.get("itemId") or "")
                    piece = ("\n\n" if said and ident != last else "") + str(params["delta"])
                    last = ident
                    streamed.add(ident)
                    said, given = said + piece, True
                    yield _event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}})
                elif method == "item/completed" and what == "agentMessage" and item.get("id") not in streamed and str(item.get("text") or "").strip():
                    piece = ("\n\n" if said else "") + str(item["text"]).strip()      # (a model that does not send word by word)
                    said, given = said + piece, True
                    yield _event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}})
                elif method == "item/started" and what == "mcpToolCall":
                    index, given = index + 1, True
                    args = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
                    used.append(str(item.get("tool") or "") + "(" + json.dumps(args)[:120] + ")")
                    yield _event({"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "mcp__jarvis__" + str(item.get("tool") or "")}})
                    yield _event({"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args)}})
                    yield _event({"type": "content_block_stop", "index": index})
                elif method == "item/completed" and what == "webSearch":
                    index, given = index + 1, True
                    yield _event({"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "WebSearch"}})
                    yield _event({"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta",
                                                                                          "partial_json": json.dumps({"query": str(item.get("query") or "")})}})
                    yield _event({"type": "content_block_stop", "index": index})
                elif method == "thread/tokenUsage/updated":
                    total = (params.get("tokenUsage") or {}).get("total") if isinstance(params.get("tokenUsage"), dict) else None
                    if isinstance(total, dict):
                        now = {"input": int(total.get("inputTokens") or 0), "cached": int(total.get("cachedInputTokens") or 0), "output": int(total.get("outputTokens") or 0)}
                        usage = {key: max(0, now[key] - kept.counted.get(key, 0)) for key in now}
                        kept.counting = now
                elif method == "error":
                    failed = params.get("error") if isinstance(params.get("error"), dict) else {}
                    if not params.get("willRetry"):
                        problem = str(failed.get("message") or problem)
                elif method == "turn/completed":
                    turn = params.get("turn") if isinstance(params.get("turn"), dict) else {}
                    status = str(turn.get("status") or "completed")
                    failed = turn.get("error") if isinstance(turn.get("error"), dict) else {}
                    problem = str(failed.get("message") or problem)
                    break
        finally:
            finished.set()
        kept.counted = dict(getattr(kept, "counting", kept.counted))
        if self.closed:
            return
        if not status and not given and not stalled:
            yield None                                  # gone before it said or did anything: nothing is lost by asking the old way
            return
        if stalled and not status:
            problem = ("ChatGPT (through Codex) worked on this for an hour without finishing, so it was stopped." if stalled[0] else
                       "ChatGPT (through Codex) stopped responding, so it was stopped.") + " Ask again to carry on."
        if status == "completed" and (said or not problem):
            self.talk.append((self.words or prompt[-1200:], said, "; ".join(used[-4:])))
            del self.talk[:-REMEMBERED]
            kept.knows = len(self.talk)
            yield {"type": "result", "is_error": False, "result": said, "usage": usage}
            return
        if not status:                                  # it went part of the way through: the next request starts another way
            self.open = None
            kept.close()
        problem = problem or ("ChatGPT was stopped." if status == "interrupted" else "")
        yield {"type": "result", "is_error": True, "result": redact(_plain(problem))[:300] or "ChatGPT (through Codex) stopped without answering.", "usage": usage,
               "model_problem": bool(REFUSED_MODEL.search(problem))}

    def _once(self, prompt: str, out_loud: bool) -> Iterator[dict]:
        """One request to a Codex started for it alone (the way every request ran before one was kept open)."""
        argv = command(self.exe, self.instructions, self.work, self.model, effort="low" if out_loud else "")
        try:
            with self.lock:
                if self.closed:
                    return
                self.proc = self.popen(argv, cwd=str(self.work), env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                aimark.mark(getattr(self.proc, "_handle", None))
            proc = self.proc
        except OSError as problem:
            yield {"type": "result", "is_error": True, "result": "Codex could not be started: " + redact(str(problem))[:200], "usage": {}}
            return
        # Codex is stopped only when it has gone quiet, never because a request of several steps takes a while. (A fixed five
        # minutes for the whole request cut long ones off between their steps.)
        heard, tools, finished, stalled = [time.monotonic()], [0], threading.Event(), []
        began = heard[0]

        def watch():
            while not finished.wait(LOOK):
                now = time.monotonic()
                if now - began > LONGEST or now - heard[0] > (TOOL_QUIET if tools[0] > 0 else QUIET):
                    stalled.append(now - began > LONGEST)
                    self._kill()
                    return

        threading.Thread(target=watch, daemon=True, name="codex-watch").start()
        said, problem, usage, done, index, used = "", "", {}, False, 0, []
        try:
            proc.stdin.write(self._asked(prompt))
            proc.stdin.close()
            for raw in proc.stdout:
                heard[0] = time.monotonic()
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(data, dict):
                    continue
                kind, item = data.get("type"), data.get("item") if isinstance(data.get("item"), dict) else {}
                what = item.get("type")
                if what == "mcp_tool_call":
                    tools[0] = max(0, tools[0] + (1 if kind == "item.started" else -1 if kind == "item.completed" else 0))
                if kind == "item.started" and what == "mcp_tool_call":
                    index += 1
                    args = item.get("arguments") if isinstance(item.get("arguments"), dict) else {}
                    used.append(str(item.get("tool") or "") + "(" + json.dumps(args)[:120] + ")")
                    yield _event({"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "mcp__jarvis__" + str(item.get("tool") or "")}})
                    yield _event({"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args)}})
                    yield _event({"type": "content_block_stop", "index": index})
                elif kind == "item.completed" and what == "web_search":
                    index += 1
                    yield _event({"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "WebSearch"}})
                    yield _event({"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta",
                                                                                          "partial_json": json.dumps({"query": str(item.get("query") or "")})}})
                    yield _event({"type": "content_block_stop", "index": index})
                elif kind == "item.completed" and what == "agent_message" and str(item.get("text") or "").strip():
                    piece = ("\n\n" if said else "") + str(item["text"]).strip()
                    said += piece
                    yield _event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}})
                elif kind == "item.completed" and what == "error":
                    message = str(item.get("message") or "")
                    if not message.startswith("Codex is ignoring"):     # (a setting this version of Codex does not know: harmless)
                        problem = message
                elif kind == "error":
                    problem = str(data.get("message") or problem)
                elif kind == "turn.failed":
                    failed = data.get("error")
                    problem = str((failed or {}).get("message") if isinstance(failed, dict) else failed or problem or "ChatGPT could not answer.")
                elif kind == "turn.completed":
                    numbers = data.get("usage") if isinstance(data.get("usage"), dict) else {}
                    cached = int(numbers.get("cached_input_tokens") or 0)
                    usage = {"input": int(numbers.get("input_tokens") or 0), "cached": cached, "output": int(numbers.get("output_tokens") or 0)}
                    done = True
            proc.wait(timeout=10)
        except (OSError, ValueError, subprocess.TimeoutExpired) as trouble:
            problem = problem or "Codex stopped: " + str(trouble)
        finally:
            finished.set()
        if self.closed:
            return
        if stalled and not done:
            problem = ("ChatGPT (through Codex) worked on this for an hour without finishing, so it was stopped." if stalled[0] else
                       "ChatGPT (through Codex) stopped responding, so it was stopped.") + " Ask again to carry on."
        if done and (said or not problem):                 # (a passing complaint along the way does not undo an answer)
            # (what it did goes with what it said, so "open it" and "the second one" next time know what was meant)
            self.talk.append((self.words or prompt[-1200:], said, "; ".join(used[-4:])))
            del self.talk[:-REMEMBERED]
            yield {"type": "result", "is_error": False, "result": said, "usage": usage}
            return
        if not problem:
            try:
                problem = " ".join((proc.stderr.read() or "").split())[-300:]
            except (OSError, ValueError):
                problem = ""
        yield {"type": "result", "is_error": True, "result": redact(_plain(problem))[:300] or "ChatGPT (through Codex) stopped without answering.", "usage": usage,
               "model_problem": bool(REFUSED_MODEL.search(problem))}      # (then only that model rests: the plan's others can answer)

    def _kill(self) -> None:
        proc = self.proc
        if proc and proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
                if proc.poll() is None:
                    proc.kill()                          # (something it had started could not be ended: it itself always can)
            else:
                proc.kill()

    def close(self) -> None:
        with self.lock:
            self.closed = True
        self._kill()
        kept, self.open = self.open, None
        if kept is not None:
            kept.close()
        try:
            self.instructions.unlink(missing_ok=True)
        except OSError:
            pass


def _end(proc) -> None:
    """Stop a Codex and everything it started (the tools helper)."""
    if proc is not None and proc.poll() is None:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            if proc.poll() is None:
                proc.kill()                          # (something it had started could not be ended: it itself always can)
        else:
            proc.kill()


class _Open:
    """A Codex kept open for one conversation (`codex app-server`: JSON lines in and out, as its own apps use it).

    It is started in the background the moment the conversation is: by the time something is asked it has its
    instructions, has started JARVIS's tools helper, and has shown that it holds no tools but JARVIS's."""

    def __init__(self, session: "CodexSession"):
        self.session, self.proc, self.thread, self.inbox = session, None, "", queue.Queue()
        self.next, self.write, self.state, self.done = 0, threading.Lock(), "", threading.Event()
        self.knows = 0                 # how many exchanges of the talk it has itself
        self.counted: dict = {}        # the tokens it had used when the last request ended
        self.why = ""
        from jcc import profiles
        threading.Thread(target=profiles.keep(self._start), daemon=True, name="codex-open").start()

    def ready(self) -> bool:
        """Wait (a moment at most) for it to be ready. False: it is not to be used."""
        self.done.wait(STARTING)
        return self.state == "ready" and self.proc is not None and self.proc.poll() is None

    def send(self, method: str, params: dict | None = None, reply: bool = True) -> int:
        with self.write:
            message = {"method": method, **({"params": params} if params is not None else {})}
            if reply:
                self.next += 1
                message["id"] = self.next
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
            return self.next

    def refuse(self, ident) -> None:
        try:
            with self.write:
                self.proc.stdin.write(json.dumps({"id": ident, "error": {"code": -32601, "message": "JARVIS does not answer this."}}) + "\n")
                self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def _call(self, method: str, params: dict, patience: float) -> dict:
        """Ask, and wait for the answer (what it says meanwhile, before any request, is nothing the assistant needs)."""
        ident, end = self.send(method, params), time.monotonic() + patience
        while True:
            try:
                message = self.inbox.get(timeout=max(0.05, end - time.monotonic()))
            except queue.Empty:
                raise OSError(method + ": no answer") from None
            if message is None:
                raise OSError(method + ": Codex stopped")
            if "id" in message and message.get("method"):
                self.refuse(message["id"])
            elif message.get("id") == ident:
                if not isinstance(message.get("result"), dict):
                    raise OSError(method + ": " + json.dumps(message.get("error"))[:200])
                return message["result"]

    def _read(self, proc) -> None:
        try:
            for raw in proc.stdout:
                try:
                    message = json.loads(raw)
                except ValueError:
                    continue
                if isinstance(message, dict):
                    self.inbox.put(message)
        except (OSError, ValueError):
            pass
        self.inbox.put(None)

    def _start(self) -> None:
        session = self.session
        try:
            others = own_servers()
            if others is None:
                raise OSError("the owner's Codex settings could not be read")
            with session.lock:
                if session.closed:
                    return
                self.proc = session.popen(server_command(session.exe, others), cwd=str(session.work), env=session.env, stdin=subprocess.PIPE,
                                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace",
                                          creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                aimark.mark(getattr(self.proc, "_handle", None))
            threading.Thread(target=self._read, args=(self.proc,), daemon=True, name="codex-open-read").start()
            from jcc import __version__
            self._call("initialize", {"clientInfo": {"name": "jarvis", "title": "JARVIS", "version": __version__},
                                      "capabilities": {"experimentalApi": True, "requestAttestation": False}}, 15)
            self.send("initialized", reply=False)
            asked = {"cwd": str(session.work), "approvalPolicy": "never", "sandbox": "read-only", "ephemeral": True, "baseInstructions": session.system}
            if session.model != DEFAULT:
                asked["model"] = session.model
            self.thread = str((self._call("thread/start", asked, 20).get("thread") or {}).get("id") or "")
            if not self.thread:
                raise OSError("no conversation was started")
            # Nothing is asked until Codex has shown what tools it holds: JARVIS's own, and no others. (This also waits
            # for the tools helper to have started, so the first request does not.)
            cursor, pages = None, 0
            while pages < 8:
                page = self._call("mcpServerStatus/list", {"threadId": self.thread, "detail": "toolsAndAuthOnly", **({"cursor": cursor} if cursor else {})}, 25)
                for server in page.get("data") or []:
                    # (only "disabled" is Codex's word that a server is off: one with no tools yet may only be starting)
                    if not isinstance(server, dict) or (server.get("name") != "jarvis" and (server.get("runtimeStatus") != "disabled" or server.get("tools"))):
                        raise OSError("it holds tools that are not JARVIS's: " + str(server.get("name") if isinstance(server, dict) else server)[:60])
                cursor, pages = page.get("nextCursor"), pages + 1
                if not cursor:
                    break
            else:
                raise OSError("too many tool servers to check")
            if self.state != "closed":
                self.state = "ready"
        except Exception as problem:  # noqa: BLE001 - whatever goes wrong, each request then simply runs Codex once, as before
            self.why, self.state = redact(str(problem))[:200], "closed" if self.state == "closed" else "failed"
            _end(self.proc)
        finally:
            self.done.set()

    def close(self) -> None:
        self.state = "closed"
        self.done.set()                                # (whoever waits for it to be ready, or for its next word, waits no longer,
        self.inbox.put(None)                           # also when its programs take their time to end)
        _end(self.proc)


# "The 'x' model is not supported when using Codex with a ChatGPT account.", and the like: that one model, not all of ChatGPT.
REFUSED_MODEL = re.compile(r"\bmodel\b.{0,80}\b(?:is not supported|not supported|not found|does not exist|is not available|no access)\b", re.I)
_listed: tuple[float, list[dict]] | None = None
_others: dict[str, tuple[float, list[dict]]] = {}          # ... of each added ChatGPT account (jcc/profiles.py): plans differ


def listed() -> list[dict]:
    """The models already read for the ChatGPT account that counts now (none is read)."""
    from jcc import profiles
    kept = _others.get(profiles.mark("codex")) if profiles.mark("codex") else _listed
    return list(kept[1]) if kept else []


def models(refresh: bool = False) -> list[dict]:
    """The models the owner's ChatGPT plan offers through Codex, best first, as [{"id", "name"}]: Codex's own list of the
    ones it shows (kept for six hours). [] when it cannot be read: then only the plan's default is offered."""
    global _listed
    from jcc import profiles
    mark = profiles.mark("codex")
    kept = _others.get(mark) if mark else _listed
    if kept and not refresh and time.time() - kept[0] < 21600:
        return list(kept[1])
    from jcc.agents import resolve_command
    from jcc.jobs import scrub_env
    exe, out = resolve_command("codex"), []
    if exe:
        try:
            done = subprocess.run([exe, "debug", "models"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                                  env=scrub_env(os.environ), creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            rows = json.loads(done.stdout or "{}").get("models") or []
            rows = sorted((r for r in rows if isinstance(r, dict)), key=lambda r: r.get("priority") if isinstance(r.get("priority"), int) else 999)
            out = [{"id": str(r["slug"]), "name": " ".join(str(r.get("display_name") or r["slug"]).split())[:60]}
                   for r in rows if r.get("visibility") == "list" and re.fullmatch(r"[\w.\-]{1,80}", str(r.get("slug") or ""))]
        except (OSError, subprocess.SubprocessError, ValueError, AttributeError, TypeError):
            out = []
    if out and mark:
        _others[mark] = (time.time(), out)
    elif out:
        _listed = (time.time(), out)
    return out


def models_known() -> list[str]:
    """The models already read (none is read now): for ordering the brains, which must not wait."""
    return [row["id"] for row in listed()]


def _plain(problem: str) -> str:
    """Codex's error, in words the owner can act on."""
    low = problem.lower()
    if "not logged in" in low or "login" in low and ("required" in low or "please" in low) or "401" in low:
        return "ChatGPT is not signed in. Sign in again in Settings, AI models & accounts. (" + problem[:160] + ")"
    return problem
