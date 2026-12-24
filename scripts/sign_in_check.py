"""Signing in to Claude and ChatGPT, on a computer that has neither tool: each is installed with its maker's own installer and
its sign-in is started, all without a window, up to the moment a person would finish on the page. Nobody signs in here: the
sign-in is then stopped, and nothing of it may be left running. For GitHub's clean test computers, not for a person's own.

    python scripts/sign_in_check.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jcc import accounts  # noqa: E402


def alive(pid: int) -> bool:
    if os.name == "nt":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0


def main() -> int:
    if not os.environ.get("CI"):
        print("This installs Claude Code and Codex and opens their sign-in pages: only for a test computer (CI is not set).")
        return 2
    # The two tools as the app's own settings name them. (Without them nothing installed would ever be found.)
    cfg, bad = types.SimpleNamespace(agents={i: types.SimpleNamespace(enabled=True, command=[i]) for i in accounts.ACCOUNTS}), 0
    for ident in accounts.ACCOUNTS:
        began, state = time.time(), ""
        (accounts.sign_in if accounts._program(cfg, ident) else accounts.install)(cfg, ident)
        while time.time() - began < 600:
            now = accounts.progress(ident)
            if now["state"] != state:
                state = now["state"]
                print(f"{ident}: {state} after {time.time() - began:.0f} s", flush=True)
            if state in ("waiting", "failed", "done", "stopped"):
                break
            time.sleep(0.5)
        going = accounts._SIGNING[ident]
        if state != "waiting":
            print(f"::error::{ident}: the sign-in page never came. {accounts.progress(ident)['why']} | last words: {accounts._last_words(going.said)}")
            bad = 1
        else:
            print(f"::notice::{ident}: its page is on {accounts.urlsplit(going.page).hostname}; a code can be pasted: {accounts.progress(ident)['code']}")
        pid = going.process.pid if going.process else 0
        accounts.stop(ident)
        time.sleep(3)
        if pid and alive(pid):
            print(f"::error::{ident}: its sign-in is still running after it was stopped.")
            bad = 1
        if accounts.progress(ident)["state"] == "waiting":
            print(f"::error::{ident}: still said to be waiting after it was stopped.")
            bad = 1
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
