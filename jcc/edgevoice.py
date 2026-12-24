"""The natural voices of Microsoft Edge, for JARVIS's own window on Windows.

Up to version 1.0 JARVIS's window was Edge's, and with no ElevenLabs key it spoke with the natural voices Edge has. Its own
window has only the older voices of Windows. So a hidden Edge says the sentences instead, with the same voices, through
the speakers Windows uses. It is started when something is to be said, driven over a private pipe like the Browser panel's
(no port is opened: jcc/webview.py), shows one empty page, and is closed after a few minutes without a word. Where there is
no Edge, or it cannot speak (no internet: those voices are Microsoft's, online), the window uses Windows' own voice.
"""
from __future__ import annotations

import itertools
import json
import os
import queue
import threading
import time
from pathlib import Path

from jcc import system

QUIET = 240.0               # seconds without a word, after which the hidden Edge is closed
MOST = 5000                 # letters in one sentence (longer is cut)
# What the empty page is given once. `said` is the way back to us (Runtime.addBinding).
PAGE = """(() => {
  const tell = (id, what, more) => said(JSON.stringify({ id, what, more: more || '' }));
  const wait = async () => { for (let i = 0; i < 60; i += 1) { const v = speechSynthesis.getVoices(); if (v.some(x => /natural/i.test(x.name))) return v;
    await new Promise(r => setTimeout(r, 100)); } return speechSynthesis.getVoices(); };
  window.jarvisVoice = {
    voices: async () => (await wait()).map(v => ({ name: v.name, lang: v.lang, localService: v.localService })),
    say: async (id, line) => {
      const voices = await wait(), lang = String(line.lang || 'en-US').toLowerCase(), base = lang.split('-')[0], is = v => v.lang.toLowerCase();
      const natural = voices.filter(v => /natural/i.test(v.name));
      const voice = voices.find(v => v.name === line.voice) || natural.find(v => is(v) === lang) || natural.find(v => is(v).startsWith(base));
      if (!voice) return tell(id, 'error', 'no-voice');
      const u = new SpeechSynthesisUtterance(line.text);
      u.voice = voice; u.lang = voice.lang; u.rate = line.rate; u.volume = line.volume;
      u.onstart = () => tell(id, 'start'); u.onboundary = () => tell(id, 'word'); u.onend = () => tell(id, 'end'); u.onerror = e => tell(id, 'error', e.error);
      (window.kept = window.kept || new Set()).add(u);                      // (an utterance nobody holds can be forgotten before it is said)
      setTimeout(() => window.kept.delete(u), 300000);
      speechSynthesis.speak(u);
    },
  };
})()"""


def find_edge() -> str | None:
    """Edge itself: no other browser has these voices."""
    if system.kind() != "windows":
        return None
    for root in (os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("LOCALAPPDATA", "")):
        path = Path(root) / r"Microsoft\Edge\Application\msedge.exe" if root else None
        if path and path.is_file():
            return str(path)
    return None


class EdgeVoice:
    def __init__(self, state_dir: Path, find=find_edge, start=None):
        self.profile = Path(state_dir) / "voice-profile"
        self.find, self.start_browser = find, start
        self.lock, self.ids = threading.RLock(), itertools.count(1)
        self.proc = self.pipe = self.tab = None
        self.waiting: dict[int, queue.Queue] = {}        # what was asked of the page, by number
        self.lines: dict[str, queue.Queue] = {}          # what is being said, by the window's name for it
        self.used, self.failed_at, self.held = 0.0, -1e9, False

    # ---------------------------------------------------------------- the hidden Edge
    def running(self) -> bool:
        return bool(self.tab and self.pipe and self.pipe.alive and self.proc.poll() is None)

    def open(self) -> bool:
        """Make sure it runs. False where it cannot (then the window speaks with Windows' own voice)."""
        with self.lock:
            self.used = time.monotonic()
            if self.running():
                return True
            if time.monotonic() - self.failed_at < 60:
                return False                             # it could not a moment ago: not tried for every sentence
            self.close()
            try:
                exe = self.find()
                if not exe:
                    raise OSError("no Edge")
                self._start(exe)
                return True
            except (OSError, ValueError, KeyError):
                self.close()
                self.failed_at = time.monotonic()
                return False

    def _start(self, exe: str) -> None:
        from jcc import webview
        from jcc.placement import no_background
        self.profile.mkdir(parents=True, exist_ok=True)
        webview.WebView._end_leftover(self.profile)
        no_background(self.profile)
        self.proc, self.pipe = (self.start_browser or webview.start_browser)(exe, [
            f"--user-data-dir={self.profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--renderer-process-limit=1",
            "--autoplay-policy=no-user-gesture-required", "about:blank"])
        (self.profile / "jarvis-browser.pid").write_text(str(self.proc.pid), "utf-8")
        page, end = None, time.monotonic() + 15
        while not page and time.monotonic() < end:
            page = next((t for t in self.pipe.call("Target.getTargets", timeout=5).get("targetInfos", []) if t.get("type") == "page"), None)
            if not page:
                time.sleep(0.05)
        if not page:
            raise ValueError("no page")
        self.tab = self.pipe.attach(page["targetId"])
        threading.Thread(target=self._listen, args=(self.tab,), daemon=True, name="edge-voice").start()
        self._ask("Runtime.enable")
        self._ask("Runtime.addBinding", {"name": "said"})
        self._ask("Runtime.evaluate", {"expression": PAGE})

    def _listen(self, tab) -> None:
        try:
            while True:
                message = tab.receive()
                if message.get("method") == "Runtime.bindingCalled" and message.get("params", {}).get("name") == "said":
                    try:
                        told = json.loads(message["params"]["payload"])
                        line = self.lines.get(str(told["id"]))
                    except (ValueError, KeyError, TypeError):
                        continue
                    if line:
                        line.put((str(told["what"]), str(told.get("more", ""))))
                elif "id" in message:
                    slot = self.waiting.pop(message["id"], None)
                    if slot:
                        slot.put(message.get("result") if "error" not in message else None)
        except OSError:
            pass
        for slot in [*self.waiting.values()]:
            slot.put(None)
        for line in [*self.lines.values()]:
            line.put(("error", "closed"))

    def _ask(self, method: str, params: dict | None = None, timeout: float = 10.0) -> dict:
        number, slot, tab = next(self.ids), queue.Queue(), self.tab
        if not tab:
            raise OSError("not running")
        self.waiting[number] = slot
        try:
            tab.send(json.dumps({"id": number, "method": method, "params": params or {}}))
            result = slot.get(timeout=timeout)
        except queue.Empty:
            result = None
        finally:
            self.waiting.pop(number, None)
        if result is None:
            raise ValueError("The hidden Edge did not answer.")
        return result

    def _run(self, expression: str, wait: bool = False, timeout: float = 10.0):
        return self._ask("Runtime.evaluate", {"expression": expression, "awaitPromise": wait, "returnByValue": True}, timeout).get("result", {}).get("value")

    # ---------------------------------------------------------------- what the window asks for
    def voices(self) -> list[dict]:
        """Its voices, the natural ones only. Empty where there are none (no Edge)."""
        if not self.open():
            return []
        try:
            found = self._run("jarvisVoice.voices()", True, 12)
        except (OSError, ValueError):
            return []
        return [v for v in found or [] if "natural" in str(v.get("name", "")).lower()]

    def say(self, ident: str, text: str, voice: str = "", lang: str = "", rate=1.0, volume=1.0):
        """Say one sentence, after those already asked for. Yields "start", "word" for each word, and at last "end" or
        "error"; an error before "start" means nothing was heard, and the window says the sentence itself."""
        text = " ".join(str(text).split())[:MOST]
        if not text or not self.open():
            yield "error"
            return
        ident, line = str(ident)[:60], queue.Queue()
        self.lines[ident] = line
        try:
            told = {"text": text, "voice": str(voice)[:200], "lang": str(lang)[:20], "rate": max(0.5, min(2.0, float(rate))), "volume": max(0.0, min(1.0, float(volume)))}
            self._run(f"jarvisVoice.say({json.dumps(ident)}, {json.dumps(told)}); 0")
            patience = 20.0                                                      # (until it begins; the sentence before may still be spoken)
            for other in [*self.lines.values()]:
                patience += 0 if other is line else 60.0
            silent = 0.0
            while True:
                try:
                    what, _ = line.get(timeout=patience)
                except queue.Empty:
                    silent += patience
                    if self.held and silent < 300:                               # paused: silence is what was asked for
                        continue
                    raise
                silent = 0.0
                self.used = time.monotonic()
                yield what
                if what in ("end", "error"):
                    return
                patience = 15.0 if what == "word" else 20.0
        except (OSError, ValueError, queue.Empty):
            yield "error"
        finally:
            self.lines.pop(ident, None)

    def steer(self, what: str) -> None:
        """cancel, pause or resume: at once. Nothing is started for it."""
        if what not in ("cancel", "pause", "resume"):
            raise ValueError("Unknown voice command.")
        self.held = what == "pause"
        if self.running():
            try:
                # (what is paused stays paused after a cancel, and would keep the next sentence silent too)
                self._run(f"speechSynthesis.{what}();{' speechSynthesis.resume();' if what == 'cancel' else ''} 0", timeout=3)
            except (OSError, ValueError):
                pass
        if what == "cancel":
            for line in [*self.lines.values()]:
                line.put(("end", ""))

    def idle_check(self) -> None:
        if self.proc and not self.lines and time.monotonic() - self.used > QUIET:
            self.close()

    def close(self) -> None:
        with self.lock:
            proc, pipe, self.proc, self.pipe, self.tab = self.proc, self.pipe, None, None, None
        if proc and proc.poll() is None:
            system.kill_tree(proc.pid)
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001 - it is ending
                pass
        if pipe:
            pipe.close()
        (self.profile / "jarvis-browser.pid").unlink(missing_ok=True)
