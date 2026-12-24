"""Accounts: connecting JARVIS to the AIs by signing in with your own account (your Claude or
ChatGPT subscription), through the tools that hold those sign-ins: Claude Code (`claude auth`) and Codex (`codex login`).
API keys for other services stay where they were (Settings, AI models; jcc/providers.py).

Nothing secret about the sign-in passes through JARVIS: each tool runs its own sign-in (its own page in the browser),
keeps its own tokens where it always does, and JARVIS only asks it whether it is signed in. The tool runs without a
window. The one thing JARVIS reads from it is the address of its sign-in page, kept in memory while the sign-in lasts
so that "Open the page again" can. No token and no key is read, shown or stored here.

Which plans work: ChatGPT's free plan includes Codex, so a free ChatGPT account answers as JARVIS's brain
(jcc/codex_brain.py) and builds software, with no key. Claude's free plan does not include Claude Code, and Anthropic
offers no other way for an app to use a free Claude account, so JARVIS says so plainly and answers with ChatGPT or a
free key instead.

When a tool is not installed, Install and sign in runs its maker's own installer (from chatgpt.com or claude.ai, the
commands their install pages give), also without a window, and then its sign-in. How far it is: progress().
"""
from __future__ import annotations

import atexit
import json
import os
import re
import subprocess
import threading
import time
from urllib.parse import urlsplit

from jcc import system

# Each account: its name, what it gives, and the tool's own commands (status, sign in, sign out).
ACCOUNTS = {
    "claude": {"name": "Claude", "about": "Your Claude subscription (Pro or Max), through Claude Code. JARVIS's main AI.",
               "status": ["auth", "status", "--json"], "login": ["auth", "login", "--claudeai"], "logout": ["auth", "logout"],
               "install": "Install Claude Code (claude.com/claude-code), then press Sign in."},
    "codex": {"name": "ChatGPT", "about": "Your ChatGPT account, the free plan included, through Codex: JARVIS's mind when Claude cannot answer (or when you pick it), and a second AI for building software.",
              "status": ["login", "status"], "login": ["login"], "logout": ["logout"],
              "install": "Install the Codex CLI (developers.openai.com/codex), then press Sign in."},
}
_CACHE: dict[str, tuple[float, dict]] = {}
FRESH = 20.0
SETTLED = 300.0                   # how old a reading may be when only deciding which brain answers
FREE_CLAUDE = ("Claude's free plan does not include Claude Code, which is how JARVIS uses a Claude account. JARVIS answers with "
               "ChatGPT (a free ChatGPT account works) or a free key instead. Claude Pro or Max would make Claude JARVIS's brain.")
# Each maker's own installer, as its install page gives it. (Windows: PowerShell; Mac and Linux: a shell.)
INSTALLERS = {
    "claude": {"windows": "irm https://claude.ai/install.ps1 | iex", "mac": "curl -fsSL https://claude.ai/install.sh | bash"},
    "codex": {"windows": "irm https://chatgpt.com/codex/install.ps1 | iex", "mac": "curl -fsSL https://chatgpt.com/codex/install.sh | sh"},
}
INSTALL_TIME, SIGN_IN_TIME = 900, 900            # seconds each may take before it is given up
# The only places a sign-in page may be on, for "Open the page again".
PAGES = ("claude.ai", "claude.com", "anthropic.com", "openai.com", "chatgpt.com")


def _program(cfg, ident: str) -> str:
    from jcc import agents
    agent = cfg.agents.get(ident)
    if not agent or not agent.enabled:
        return ""
    return agents.resolve_command(agent.command[0]) or ""


def _run(argv: list[str], seconds: float = 20) -> tuple[int, str]:
    try:
        done = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds,
                              stdin=subprocess.DEVNULL, creationflags=system.no_window())
        return done.returncode, (done.stdout or "") + (done.stderr or "")
    except (OSError, subprocess.SubprocessError) as problem:
        return 1, str(problem)


def read(output: str, ident: str, code: int) -> dict:
    """What a tool says about its sign-in, in a few words (never its tokens, nor the address it is signed in with)."""
    if ident == "claude":
        try:
            data = json.loads(output[output.index("{"):output.rindex("}") + 1])
        except ValueError:                             # (no answer, or not one that can be read: not the same as signed out)
            return {"signed_in": False, "how": "", "unread": True}
        method = str(data.get("authMethod") or "")
        plan = str(data.get("subscriptionType") or data.get("planTier") or "").lower()[:20]
        out = {"signed_in": data.get("loggedIn") is True,
               "how": {"claude.ai": "with your Claude account", "console": "with an Anthropic Console account", "api_key": "with an API key"}.get(method, method)[:60]}
        if plan:
            out["plan"] = plan
        if out["signed_in"] and method == "claude.ai" and plan == "free":
            out["note"] = FREE_CLAUDE
        return out
    text = " ".join(output.split())
    signed = code == 0 and "logged in" in text.lower() and "not logged in" not in text.lower()
    how = "with your ChatGPT account" if "chatgpt" in text.lower() else "with an API key" if "api key" in text.lower() else ""
    return {"signed_in": signed, "how": how}


def _one(cfg, ident: str, fresh: bool = False, most: float = FRESH) -> dict:
    spec = ACCOUNTS[ident]
    program = _program(cfg, ident)
    row = {"id": ident, "name": spec["name"], "about": spec["about"], "installed": bool(program), "signed_in": False, "how": "", "install": spec["install"],
           "can_install": system.kind() in INSTALLERS[ident]}
    if program:
        known = _CACHE.get(ident)
        if known and not fresh and time.time() - known[0] < most:
            row.update(known[1])
        else:
            code, out = _run([program, *spec["status"]])
            seen = read(out, ident, code)
            _CACHE[ident] = (time.time(), seen)
            row.update(seen)
    return row


def status(cfg, fresh: bool = False, most: float = FRESH, only: str = "") -> list[dict]:
    if only and only not in ACCOUNTS:
        raise ValueError("That is not an account JARVIS can sign in to.")
    if fresh:
        from jcc import agents
        agents.resolve_command.cache_clear()             # (it may have been installed a moment ago)
    return [_one(cfg, ident, fresh, most) for ident in ([only] if only else ACCOUNTS)]


_READING: set[str] = set()


def known(cfg, ident: str, wait: bool = True) -> dict:
    """What is known of one account when only choosing which brain answers. A reading up to a few minutes old does; an
    older one is used while it is read again in the background, so no request waits for it. With none at all it is read
    now, or (wait=False) {} is returned and it is read in the background."""
    held = _CACHE.get(ident)
    if held and time.time() - held[0] < SETTLED:
        return {"installed": True, **held[1]}
    if held or not wait:
        if ident not in _READING:
            _READING.add(ident)

            def again():
                try:
                    _one(cfg, ident, most=0)
                finally:
                    _READING.discard(ident)
            threading.Thread(target=again, daemon=True, name="account-" + ident).start()
        return {"installed": True, **held[1]} if held else {}
    return _one(cfg, ident, most=SETTLED)


def claude_off(cfg) -> bool:
    """Is it known that Claude cannot answer here (not installed, not signed in, or on its free plan)? Not known: False."""
    seen = known(cfg, "claude", wait=False)
    return bool(seen) and not seen.get("unread") and bool(seen.get("note") or not (seen.get("installed") and seen.get("signed_in")))


def chatgpt_ready(cfg, wait: bool = True) -> bool:
    """Can ChatGPT answer as JARVIS's brain: Codex installed and signed in (jcc/codex_brain.py)."""
    row = known(cfg, "codex", wait)
    return bool(row.get("installed") and row.get("signed_in"))


class _SignIn:
    """One sign-in on its way: the tool's installer if it needs one, then its own sign-in, both without a window."""

    def __init__(self, cfg, ident: str, install: bool):
        self.cfg, self.ident, self.state = cfg, ident, "installing" if install else "opening"
        self.why = self.page = self.said = ""
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.stopped = False
        threading.Thread(target=self._run, args=(install,), daemon=True, name="sign-in-" + ident).start()

    @property
    def running(self) -> bool:
        return self.state in ("installing", "opening", "waiting")

    def shown(self) -> dict:
        return {"state": self.state, "why": self.why, "page": bool(self.page), "code": self.running and "paste code" in self.said.lower()}

    def _start(self, argv: list[str], seconds: float, **more) -> int:
        """Run it to its end, reading what it says as it says it (a question it asks has no line end)."""
        with self.lock:
            if self.stopped:
                return -1
            own = {} if os.name == "nt" else {"start_new_session": True}
            self.process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            creationflags=system.no_window(), **own, **more)
        self.said = ""
        late = threading.Timer(seconds, self._late)
        late.daemon = True
        late.start()
        try:
            while True:
                piece = os.read(self.process.stdout.fileno(), 4096)
                if not piece:
                    break
                self.said = (self.said + piece.decode("utf-8", "replace"))[-20000:]
                if self.state in ("opening", "waiting") and not self.page:
                    self.page = _page(self.said)
                    if self.page:
                        self.state = "waiting"
            return self.process.wait()
        finally:
            late.cancel()
            for pipe in (self.process.stdin, self.process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass

    def _late(self) -> None:
        self.why = "It took too long, so it was stopped."
        self._kill()

    def _kill(self) -> None:
        process = self.process
        if process and process.poll() is None:
            if os.name == "nt":              # (with what it started: an installer runs programs of its own)
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=system.no_window())
            else:
                import signal
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except OSError:
                    process.terminate()

    def _run(self, install: bool) -> None:
        name = ACCOUNTS[self.ident]["name"]
        try:
            if install:
                script = INSTALLERS[self.ident][system.kind()]
                argv = (["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", "$ProgressPreference='SilentlyContinue'; " + script]
                        if os.name == "nt" else ["/bin/bash", "-c", "set -o pipefail; " + script])
                code = self._start(argv, INSTALL_TIME, env=_installer_env())
                if self.stopped:
                    return self._end("stopped")
                _forget_programs()
                if not _program(self.cfg, self.ident):
                    return self._end("failed", self.why or _install_problem(self.said, name, code))
                self.state = "opening"
            program = _program(self.cfg, self.ident)
            code = self._start([program, *ACCOUNTS[self.ident]["login"]], SIGN_IN_TIME)
            if self.stopped:
                return self._end("stopped")
            _CACHE.pop(self.ident, None)
            if _one(self.cfg, self.ident, fresh=True)["signed_in"]:
                return self._end("done")
            self._end("failed", self.why or ("The page was closed before it was done. Nothing was changed." if code == 0 or self.page
                                             else name + "’s sign-in could not be started. " + _last_words(self.said)))
        except (OSError, ValueError) as problem:
            self._end("failed", f"{name}’s sign-in could not be started. {problem}")

    def _end(self, state: str, why: str = "") -> None:
        self.page = self.said = ""
        self.why, self.state = why.strip(), state

    def stop(self) -> None:
        with self.lock:
            self.stopped = True
        self._kill()

    def answer(self, code: str) -> None:
        if self.process and self.process.stdin and self.running:
            self.process.stdin.write(code.encode("utf-8") + b"\n")
            self.process.stdin.flush()


_SIGNING: dict[str, _SignIn] = {}
_SIGNING_LOCK = threading.Lock()


def _page(text: str) -> str:
    """The address of the sign-in page in what a tool has said, when it is all there and on its maker's own site."""
    plain = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]", "", text)
    for found in re.finditer(r"https://[^\s\x00-\x1f\"'<>]+(?=\s)", plain):
        host = urlsplit(found.group()).hostname or ""
        if "auth" in found.group() and any(host == site or host.endswith("." + site) for site in PAGES):
            return found.group()
    return ""


def _installer_env() -> dict[str, str]:
    """What a maker's installer starts with. On Windows its own tools come first: OpenAI's installer unpacks with "tar", and
    the one that comes with Git, first on some computers, takes C:\\ for the name of another computer."""
    env = {**os.environ, "CODEX_NON_INTERACTIVE": "1"}
    if os.name == "nt":
        env["PATH"] = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32") + os.pathsep + os.environ.get("PATH", "")
    return env


def _last_words(said: str) -> str:
    lines = [" ".join(line.split()) for line in re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", said).splitlines() if line.strip()]
    return re.sub(r"https?://\S+", "", lines[-1])[:160].strip() if lines else ""


def _install_problem(said: str, name: str, code: int) -> str:
    if re.search(r"could not resolve|remote name could not be|unable to connect|no such host|timed out|network is unreachable", said, re.I):
        return f"{name}’s app could not be downloaded. Check that you are online, then try again."
    return f"{name}’s app could not be installed. " + _last_words(said)


def _forget_programs() -> None:
    from jcc import agents
    agents.resolve_command.cache_clear()


def _begin(cfg, ident: str, install: bool) -> dict:
    _CACHE.pop(ident, None)
    with _SIGNING_LOCK:
        going = _SIGNING.get(ident)
        if going and going.running:
            going.stop()                                 # (started again: its first page is no use any more)
            going_ends = time.time() + 5
            while going.running and time.time() < going_ends:
                time.sleep(0.05)
        _SIGNING[ident] = _SignIn(cfg, ident, install)
    return {"started": True, "name": ACCOUNTS[ident]["name"]}


def install(cfg, ident: str) -> dict:
    """Install the tool with its maker's own installer, then start its sign-in."""
    spec = ACCOUNTS.get(ident)
    if not spec:
        raise ValueError("That is not an account JARVIS can set up.")
    if not INSTALLERS[ident].get(system.kind()):
        raise ValueError(spec["install"])
    return _begin(cfg, ident, True)


def sign_in(cfg, ident: str) -> dict:
    """Start the tool's own sign-in: it opens its page in the browser. progress() says how it goes."""
    spec = ACCOUNTS.get(ident)
    if not spec:
        raise ValueError("That is not an account JARVIS can sign in to.")
    if not _program(cfg, ident):
        raise ValueError(spec["install"])
    return _begin(cfg, ident, False)


def progress(ident: str) -> dict:
    """How a sign-in goes: "installing", "opening" (its page), "waiting" (for the person), "done", "failed" (and why),
    "stopped", or "" when none was started. "code": it asks for a code its page shows. No program is started to answer."""
    if ident not in ACCOUNTS:
        raise ValueError("That is not an account JARVIS can sign in to.")
    going = _SIGNING.get(ident)
    return {"id": ident, **(going.shown() if going else {"state": "", "why": "", "page": False, "code": False})}


def stop(ident: str) -> dict:
    going = _SIGNING.get(ident)
    if going and going.running:
        going.stop()
    return progress(ident)


def open_page(ident: str) -> dict:
    """The sign-in page once more, for someone who closed it."""
    going = _SIGNING.get(ident)
    if not going or not going.running or not going.page:
        raise ValueError("That sign-in is not waiting any more. Start it again.")
    import webbrowser
    webbrowser.open(going.page)
    return {"opened": True}


def give_code(ident: str, code: str) -> dict:
    """The code a sign-in page shows when it could not reach this computer, passed on to the tool that asked for it."""
    going, code = _SIGNING.get(ident), str(code).strip()
    if not code or len(code) > 2000 or any(ord(c) < 32 for c in code):
        raise ValueError("Paste the code the page shows.")
    if not going or not going.running:
        raise ValueError("That sign-in is not waiting any more. Start it again.")
    going.answer(code)
    return progress(ident)


def stop_all() -> None:
    """When JARVIS closes: no sign-in is left waiting behind it."""
    for going in list(_SIGNING.values()):
        if going.running:
            going.stop()


atexit.register(stop_all)


def sign_out(cfg, ident: str) -> dict:
    spec = ACCOUNTS.get(ident)
    if not spec:
        raise ValueError("That is not an account JARVIS can sign out of.")
    program = _program(cfg, ident)
    if not program:
        raise ValueError(spec["name"] + " is not installed.")
    code, out = _run([program, *spec["logout"]], 30)
    _CACHE.pop(ident, None)
    if code != 0:
        raise ValueError((spec["name"] + " could not sign out: " + " ".join(out.split()))[:200])
    return {"signed_out": True}

