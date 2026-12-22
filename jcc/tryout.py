"""A throwaway room in which something JARVIS built can be tried the way a person would use it.

The page opens in a hidden browser of its own: an empty profile without any of the owner's sign-ins, deleted afterwards.
It is served by a small read-only server on this computer, and the browser's only way out is a gate (Gate) that lets it
fetch public scripts and fonts and refuses everything else. So trying a page as a user cannot send a message, buy
something, or reach another program on this computer, JARVIS itself included, whatever the page or a model asks for. That
is held by the browser's settings and the gate, never by an instruction to a model.

What can be done in the room is a short list of things a person does (ACTIONS). There is no way to run code in it.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import select
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from jcc import system

# Public places pages take their scripts and fonts from. Fetching from them sends nobody anything.
LIBRARY_HOSTS = frozenset({"cdn.jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com", "esm.sh", "code.jquery.com",
                           "cdn.tailwindcss.com", "fonts.googleapis.com", "fonts.gstatic.com"})
DESKTOP, PHONE = (1280, 800), (390, 844)
ACTIONS = ("click", "click_at", "type", "press", "select", "scroll", "wait", "back", "reload", "open", "size", "fresh")
KEYS = {"Enter": (13, "\r"), "Tab": (9, ""), "Escape": (27, ""), "Backspace": (8, ""), "Delete": (46, ""), "Space": (32, " "),
        "ArrowLeft": (37, ""), "ArrowUp": (38, ""), "ArrowRight": (39, ""), "ArrowDown": (40, ""), "Home": (36, ""), "End": (35, ""),
        "PageUp": (33, ""), "PageDown": (34, "")}
PAGE_FOLDERS = ("", "dist", "build", "out", "public", "www", "site", "docs", "website", "web", "src")
CALL_SECONDS = 12


class TryoutError(Exception):
    """Something could not be tried. The message is a plain sentence for the owner."""


class PageStuck(TryoutError):
    """The page stopped answering, as it would for a person: a finding rather than a fault of the room."""


# ---------------------------------------------------------------------- what there is to open
def can_open() -> bool:
    """Whether this computer can open a page in the closed-off browser (Windows only for now)."""
    return os.name == "nt"


def page_in(folder: Path) -> tuple[Path, str] | None:
    """(the folder to serve, the page to open) for a build that opens by itself, or None when it has to be started first."""
    folder = Path(folder)
    for name in PAGE_FOLDERS:
        page = folder / name / "index.html"
        if page.is_file() and not page.is_symlink() and not _needs_building(page):
            return page.parent, "index.html"
    pages = [p for p in sorted(folder.glob("*.html")) if p.is_file() and not p.is_symlink() and not _needs_building(p)]
    return (folder, pages[0].name) if len(pages) == 1 else None


def _needs_building(page: Path) -> bool:
    """A page that loads .tsx, .ts, .jsx, .vue or .svelte only works once its own tools have built it."""
    try:
        text = page.read_text("utf-8", errors="replace")[:200_000]
    except OSError:
        return True
    return bool(re.search(r"""<script[^>]+src=["'][^"']+\.(tsx?|jsx|vue|svelte)["']""", text, re.I)) or "%PUBLIC_URL%" in text


class _Quiet(ThreadingHTTPServer):
    """A small server for one browser. That browser is ended without a goodbye, which is no error worth printing."""
    daemon_threads = True

    def handle_error(self, request, client_address) -> None:
        pass


class Site:
    """Serves one folder to the room, to be read and nothing else."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.built = self.root.name in ("dist", "build", "out")   # (an app with addresses of its own: they all open its one page)
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                site.answer(self)

            do_HEAD = do_GET

            def log_message(self, *args):
                pass

        self.httpd = _Quiet(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="tryout-site").start()

    def file_for(self, path: str) -> Path | None:
        """The file an address means, or None. Nothing outside the folder, and nothing whose name starts with a dot
        (.env, .git): a page has no use for them, and what a page shows is shown to a model."""
        parts = [p for p in unquote(urlparse(path).path).replace("\\", "/").split("/") if p]
        if any(p.startswith(".") or ":" in p or "\0" in p for p in parts):
            return None
        try:
            found = self.root.joinpath(*parts).resolve()
            if found.is_dir():
                found = found / "index.html"
            if self.built and not found.exists() and "." not in found.name:
                found = self.root / "index.html"
            return found if found.is_file() and found.resolve().is_relative_to(self.root) else None
        except (OSError, ValueError):
            return None

    def answer(self, request) -> None:
        found = self.file_for(request.path) if request.headers.get("Host") == f"127.0.0.1:{self.port}" else None
        body = found.read_bytes() if found else b"Not found"
        kind = (mimetypes.guess_type(found.name)[0] or "application/octet-stream") if found else "text/plain"
        if found and found.suffix.lower() in (".js", ".mjs"):
            kind = "text/javascript"                    # (Windows' own list of file kinds is sometimes wrong about these)
        try:
            request.send_response(200 if found else 404)
            request.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
            request.send_header("Content-Length", str(len(body)))
            request.send_header("Cache-Control", "no-store")
            request.end_headers()
            if request.command != "HEAD":
                request.wfile.write(body)
        except OSError:
            pass                                        # the browser stopped listening

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


class Gate:
    """The room's only way out. A secure connection to one of LIBRARY_HOSTS passes; everything else is refused."""

    def __init__(self, hosts=LIBRARY_HOSTS):
        self.hosts = frozenset(hosts)
        gate = self

        class Handler(BaseHTTPRequestHandler):
            def do_CONNECT(self):
                gate.connect(self)

            def refuse(self):
                try:
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                except OSError:
                    pass
                self.close_connection = True

            do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = refuse

            def log_message(self, *args):
                pass

        self.httpd = _Quiet(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="tryout-gate").start()

    def connect(self, request) -> None:
        host, _, port = request.path.rpartition(":")
        if host.lower() not in self.hosts or port != "443":
            return request.refuse()
        try:
            out = socket.create_connection((host, 443), timeout=10)
        except OSError:
            return request.refuse()
        request.close_connection = True
        with out:
            try:
                request.send_response(200)
                request.end_headers()
                ends = {request.connection: out, out: request.connection}
                while True:
                    ready, _, _ = select.select(list(ends), [], [], 30)
                    if not ready:
                        return
                    for end in ready:
                        data = end.recv(1 << 16)
                        if not data:
                            return
                        ends[end].sendall(data)
            except OSError:
                return

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


# ---------------------------------------------------------------------- what the page looks like to a person
# Runs beside the page in a world of its own: the page cannot see it or change what it says. Links that would open another
# program (mail, phone, an app) are stopped and noted.
WATCH = r"""(()=>{ if (globalThis.jarvisRoom) return;
const R = globalThis.jarvisRoom = {els: [], left: []};
addEventListener('click', e => { const a = e.composedPath().find(n => n.tagName === 'A' && n.href);
  if (a && !/^(https?|javascript|blob|data|about):/i.test(a.href)) { e.preventDefault(); R.left.push(String(a.href).slice(0, 200)); } }, true);
const squash = s => String(s || '').replace(/\s+/g, ' ').trim();
const ROLES = 'button link tab checkbox radio menuitem switch option slider textbox combobox'.split(' ');
const shown = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && (!el.checkVisibility || el.checkVisibility({opacityProperty: true, visibilityProperty: true})); };
const role = el => { const given = el.getAttribute('role'); if (ROLES.includes(given)) return given;
  const t = el.tagName; if (t === 'A' && el.hasAttribute('href')) return 'link'; if (t === 'BUTTON' || t === 'SUMMARY') return 'button'; if (t === 'SELECT') return 'list';
  if (t === 'TEXTAREA' || el.isContentEditable && !(el.parentElement && el.parentElement.isContentEditable)) return 'text box';
  if (t === 'INPUT') return ({checkbox: 'checkbox', radio: 'radio', range: 'slider', submit: 'button', button: 'button', reset: 'button', image: 'button', file: 'file picker', color: 'colour picker'})[el.type] || (el.type === 'hidden' ? '' : 'text box');
  if (t === 'CANVAS') return 'canvas';
  if (el.hasAttribute('onclick') || el.tabIndex >= 0 && el.hasAttribute('tabindex')) return 'clickable';
  const p = el.parentElement; if (getComputedStyle(el).cursor === 'pointer' && !(p && getComputedStyle(p).cursor === 'pointer') && t !== 'LABEL') return 'clickable';
  return ''; };
const name = el => { const by = (el.getAttribute('aria-labelledby') || '').split(/\s+/).map(i => i && el.ownerDocument.getElementById(i)).filter(Boolean).map(n => n.textContent).join(' ');
  const labels = el.labels && [...el.labels].map(l => l.innerText).join(' '), field = /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName);
  const pressed = field && /^(submit|button|reset)$/.test(el.type) ? el.value || el.type : '';
  return squash(el.getAttribute('aria-label') || by || labels || pressed || (field ? '' : el.innerText) || el.getAttribute('alt') || el.title || el.placeholder ||
    [...el.querySelectorAll('img[alt],svg title')].map(n => n.alt || n.textContent).join(' ')).slice(0, 90); };
R.outline = () => { const lines = [], seen = {}; R.els = []; let size = 0;
  const say = s => { if (size < 9000) { lines.push(s); size += s.length; } };
  const walk = (node) => { for (const n of node.childNodes) {
    if (n.nodeType === 3) { const s = squash(n.data); if (s && n.parentElement && shown(n.parentElement)) say('  "' + s.slice(0, 240) + '"'); continue; }
    if (n.nodeType !== 1 || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|HEAD)$/.test(n.tagName)) continue;
    if (getComputedStyle(n).display === 'none') continue;
    const what = role(n);
    if (what && shown(n)) { const called = name(n), key = what + '|' + called, nth = seen[key] = (seen[key] || 0) + 1, r = n.getBoundingClientRect();
      R.els.push({el: n, role: what, name: called, nth}); let s = '[' + R.els.length + '] ' + what + ' ' + (called ? JSON.stringify(called) : '(no name)');
      if (n.disabled || n.getAttribute('aria-disabled') === 'true') s += ' disabled'; if (n.checked || n.getAttribute('aria-checked') === 'true') s += ' checked';
      if (/^(aria-)?/.test('') && n.getAttribute('aria-expanded')) s += ' expanded=' + n.getAttribute('aria-expanded');
      if (what === 'text box' && n.value) s += ' holds ' + JSON.stringify(n.type === 'password' ? '(hidden)' : String(n.value).slice(0, 90));
      if (what === 'text box' && n.type && n.type !== 'text' && n.type !== 'textarea') s += ' kind=' + n.type; if (n.required) s += ' required';
      if (what === 'list') s += ' chosen ' + JSON.stringify(squash(n.selectedOptions[0] && n.selectedOptions[0].text)) + ' of ' + JSON.stringify([...n.options].slice(0, 20).map(o => squash(o.text)));
      if (what === 'canvas') s += ' at ' + [r.left, r.top, r.right, r.bottom].map(Math.round).join(',');
      if (r.top >= innerHeight) s += ' (further down)'; else if (r.bottom <= 0) s += ' (further up)'; say(s);
      if (/^(button|link|list|text box|tab|option)$/.test(what)) continue; }
    else if (/^H[1-6]$/.test(n.tagName) && shown(n)) { say('# ' + squash(n.innerText).slice(0, 200)); if (!n.querySelector('a,button,input')) continue; }
    else if (n.tagName === 'IMG' && shown(n)) say('  picture ' + JSON.stringify(n.alt || '(no description)'));
    if (n.shadowRoot) walk(n.shadowRoot); if (n.tagName === 'IFRAME') say('  (another page is shown here, in a frame)'); else walk(n); } };
  if (document.body) walk(document.body); if (size >= 9000) lines.push('(there is more on the page than is listed here)');
  return lines.join('\n'); };
R.facts = () => { const d = document.documentElement, left = R.left.splice(0), wide = Math.round(d.scrollWidth - innerWidth);
  const broken = [...document.images].filter(i => i.complete && !i.naturalWidth && i.getAttribute('src')).map(i => i.getAttribute('src').slice(0, 120)).slice(0, 5);
  let edge = ''; if (wide > 2) { const far = [...document.querySelectorAll('body *')].filter(shown).sort((a, b) => b.getBoundingClientRect().right - a.getBoundingClientRect().right)[0];
    if (far) edge = squash(role(far) + ' ' + far.tagName.toLowerCase() + ' ' + name(far)).slice(0, 90); }
  return {title: document.title.slice(0, 120), wide: wide > 2 ? wide : 0, edge, broken, left, below: Math.max(0, Math.round(d.scrollHeight - innerHeight - scrollY))}; };
R.at = i => { const one = R.els[i - 1]; if (!one || !one.el.isConnected) return null; const {el} = one;
  el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'}); const r = el.getBoundingClientRect();
  const x = Math.min(innerWidth - 1, Math.max(0, r.left + r.width / 2)), y = Math.min(innerHeight - 1, Math.max(0, r.top + r.height / 2));
  let top = document.elementFromPoint(x, y); while (top && top.shadowRoot && top.shadowRoot.elementFromPoint(x, y) && top.shadowRoot.elementFromPoint(x, y) !== top) top = top.shadowRoot.elementFromPoint(x, y);
  const label = top && top.closest && top.closest('label'), clear = !top || el.contains(top) || top.contains(el) || label && label.control === el;
  return {x, y, role: one.role, name: one.name, nth: one.nth, covered: clear ? '' : squash(top.tagName.toLowerCase() + ' ' + (top.innerText || top.className || '')).slice(0, 80)}; };
// What tells one "Delete" from the next: the words beside it, in the smallest part of the page that has any.
const beside = e => { for (let p = e.el.parentElement, n = 0; p && n < 5; p = p.parentElement, n++) { const s = squash(squash(p.innerText).split(e.name).join(' ')); if (s) return s.slice(0, 60); } return ''; };
R.targets = () => { R.outline(); const n = {}, same = {}; for (const e of R.els) { e.pos = n[e.role] = (n[e.role] || 0) + 1; same[e.role + '|' + e.name] = e.nth; }
  return R.els.map(e => ({role: e.role, name: e.name, nth: e.nth, pos: e.pos, of: n[e.role], ...(same[e.role + '|' + e.name] > 1 ? {beside: beside(e)} : {})})); };
R.find = t => { const all = R.targets(), same = e => !t.role || e.role === t.role; let i = all.findIndex(e => same(e) && e.name === t.name && e.nth === (t.nth || 1));
  if (i < 0 && t.pos) i = all.findIndex(e => e.role === t.role && e.pos === t.pos && e.of === t.of); return i + 1; };
R.choose = (i, text) => { const one = R.els[i - 1], el = one && one.el; if (!el || el.tagName !== 'SELECT') return false;
  const o = [...el.options].find(o => squash(o.text) === squash(text) || o.value === text); if (!o) return false;
  el.value = o.value; el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); return true; };
R.clear = i => { const el = R.els[i - 1] && R.els[i - 1].el; if (!el) return false; el.focus(); if (el.select) el.select(); else getSelection().selectAllChildren(el); return true; };
})()"""


class Room:
    """One throwaway browser with one page in it. Use as a context: leaving it ends the browser and deletes its profile."""

    def __init__(self, address: str, *, gate_port: int):
        self.address, self.origin = address, "{0.scheme}://{0.netloc}".format(urlparse(address))
        self.gate_port = gate_port
        self.proc = self.pipe = self.tab = self.profile = None
        self.lock, self.next, self.waiting = threading.Lock(), 0, {}
        self.world = self.frame = None
        self.requests, self.busy, self.crashed = {}, set(), False
        self.notes: list[str] = []
        self.refused: set[str] = set()                  # outside places the page wanted and did not get
        self.size = "desktop"
        self.ours = ""

    # ------------------------------------------------------------------ opening and closing
    def __enter__(self) -> "Room":
        try:
            self._start()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _start(self) -> None:
        from jcc import webview
        if not can_open():
            raise TryoutError("Trying a page as a user works on Windows only for now.")
        exe = webview.find_browser()
        if not exe:
            raise TryoutError("Microsoft Edge or Google Chrome is needed to try a page.")
        self.profile = Path(tempfile.mkdtemp(prefix="jarvis-tryout-"))
        from jcc.placement import no_background
        no_background(self.profile)
        read_fd, write_fd, browser_in, browser_out = webview._open_pipes()
        startup = subprocess.STARTUPINFO()
        startup.lpAttributeList = {"handle_list": [browser_in, browser_out]}
        try:
            self.proc = subprocess.Popen(browser_argv(exe, self.profile, f"{browser_in},{browser_out}", self.gate_port, urlparse(self.address).port),
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startup,
                                         env=system.browser_env(), creationflags=subprocess.CREATE_NO_WINDOW)
        finally:
            import _winapi
            for handle in (browser_in, browser_out):
                _winapi.CloseHandle(handle)
        self.pipe = webview.Pipe(read_fd, write_fd)
        self.pipe.events = self._browser_event
        try:
            self.ours = self._first_page()
            self.pipe.call("Browser.setDownloadBehavior", {"behavior": "deny", "eventsEnabled": True})
            self.pipe.call("Target.setDiscoverTargets", {"discover": True})
            self.tab = self.pipe.attach(self.ours)
        except ValueError as e:
            raise TryoutError(str(e)) from None
        threading.Thread(target=self._read, daemon=True, name="tryout-page").start()
        for method, params in (("Page.enable", {}), ("Runtime.enable", {}), ("Network.enable", {}), ("Inspector.enable", {}),
                               ("Page.setInterceptFileChooserDialog", {"enabled": True}),
                               ("Page.addScriptToEvaluateOnNewDocument", {"source": WATCH, "worldName": "jarvis"})):
            self.call(method, params)
        self.frame = self.call("Page.getFrameTree")["frameTree"]["frame"]["id"]
        self.do({"do": "size", "to": "desktop"})
        self._go(self.address)

    def _first_page(self) -> str:
        until = time.monotonic() + 20
        while time.monotonic() < until:
            if self.proc.poll() is not None or not self.pipe.alive:
                break
            try:
                pages = [t for t in self.pipe.call("Target.getTargets", timeout=5)["targetInfos"] if t.get("type") == "page"]
            except ValueError:
                pages = []
            if pages:
                return pages[0]["targetId"]
            time.sleep(0.1)
        raise TryoutError("The browser for trying the page could not start.")

    def close(self) -> None:
        if self.proc and self.proc.poll() is None:
            system.kill_tree(self.proc.pid)
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                pass
        if self.pipe:
            self.pipe.close()
        if self.profile:
            for _ in range(20):                          # (Windows lets go of an ended browser's files a moment later)
                shutil.rmtree(self.profile, ignore_errors=True)
                if not self.profile.exists():
                    break
                time.sleep(0.25)

    # ------------------------------------------------------------------ talking to the browser
    def call(self, method: str, params: dict | None = None, timeout: float = CALL_SECONDS) -> dict:
        with self.lock:
            self.next += 1
            ident, slot = self.next, {"event": threading.Event(), "answer": None}
            self.waiting[ident] = slot
        try:
            self.tab.send(json.dumps({"id": ident, "method": method, "params": params or {}}))
        except OSError:
            raise TryoutError("The browser for trying the page stopped.") from None
        answered = slot["event"].wait(timeout)
        self.waiting.pop(ident, None)
        if self.crashed:
            raise PageStuck("The page crashed.")
        if not answered:
            raise PageStuck("The page stopped responding.")
        if slot["answer"] is None:
            raise TryoutError("The browser for trying the page stopped.")
        if "error" in slot["answer"]:
            raise TryoutError("The browser could not do that: " + str(slot["answer"]["error"].get("message", ""))[:200])
        return slot["answer"].get("result") or {}

    def _read(self) -> None:
        try:
            while True:
                said = self.tab.receive()
                if "id" in said:
                    slot = self.waiting.get(said["id"])
                    if slot:
                        slot["answer"] = said
                        slot["event"].set()
                else:
                    self._page_event(said.get("method"), said.get("params") or {})
        except OSError:
            for slot in list(self.waiting.values()):
                slot["event"].set()

    def _note(self, text: str) -> None:
        text = re.sub(r"\s+", " ", text).strip()[:400]
        if len(self.notes) < 40 and text not in self.notes:
            self.notes.append(text)

    def _place(self, url: str) -> str:
        return url[len(self.origin):] or "/" if url.startswith(self.origin + "/") else url

    def _browser_event(self, method: str, params: dict) -> None:
        if method == "Browser.downloadWillBegin":
            self._note(f"A download started: {params.get('suggestedFilename', '')} (not kept in this test)")
        elif method in ("Target.targetCreated", "Target.targetInfoChanged"):
            info = params.get("targetInfo") or {}
            if info.get("type") == "page" and info.get("targetId") != self.ours and self.ours:
                where = info.get("url", "")
                if where and where != "about:blank":
                    self._note("A new tab opened: " + self._place(where) + " (closed again in this test)")
                # On a thread of its own: this one is the only reader, and the answer has to come through it.
                threading.Thread(target=self._shut, args=(info["targetId"],), daemon=True).start()

    def _shut(self, target: str) -> None:
        time.sleep(0.3)                                  # (long enough for the new tab to say which address it is for)
        try:
            self.pipe.call("Target.closeTarget", {"targetId": target}, timeout=5)
        except ValueError:
            pass

    def _page_event(self, method: str, p: dict) -> None:
        if method == "Runtime.executionContextCreated":
            context = p["context"]
            if context.get("name") == "jarvis" and (context.get("auxData") or {}).get("frameId") == self.frame:
                self.world = context["id"]
        elif method == "Runtime.executionContextsCleared":
            self.world = None
        elif method == "Runtime.exceptionThrown":
            detail = p.get("exceptionDetails") or {}
            said = (detail.get("exception") or {}).get("description") or detail.get("text", "")
            self._note("Error in the page's code: " + str(said).split("\n    at ")[0])
        elif method == "Runtime.consoleAPICalled" and p.get("type") == "error":
            said = " ".join(str(a.get("value", a.get("description", ""))) for a in p.get("args") or [])
            self._note("The page logged an error: " + said)
        elif method == "Page.javascriptDialogOpening":
            self._note(f"A {p.get('type')} box appeared: \"{p.get('message', '')}\" (answered OK)")
            answer = {"accept": True, **({"promptText": p.get("defaultPrompt") or "Test"} if p.get("type") == "prompt" else {})}
            try:
                self.tab.send(json.dumps({"id": 0, "method": "Page.handleJavaScriptDialog", "params": answer}))
            except OSError:
                pass
        elif method == "Page.fileChooserOpened":
            self._note("The page asked for a file (none is given in this test)")
        elif method == "Inspector.targetCrashed":
            self.crashed = True
            for slot in list(self.waiting.values()):
                slot["event"].set()
        elif method and method.startswith("Network."):
            self._network(method, p)

    def _network(self, method: str, p: dict) -> None:
        ident = p.get("requestId")
        if method == "Network.requestWillBeSent":
            self.requests[ident] = (p.get("request") or {}).get("url", "")
            self.busy.add(ident)
        elif method == "Network.webSocketCreated":
            self._outside(p.get("url", ""))
        elif method == "Network.responseReceived":
            answer = p.get("response") or {}
            status, url = int(answer.get("status") or 0), str(answer.get("url", ""))
            if status >= 400 and not url.endswith("/favicon.ico") and not self._outside(url):
                self._note(f"Not found or refused ({status}): {self._place(url)[:160]}")
        elif method in ("Network.loadingFinished", "Network.loadingFailed"):
            self.busy.discard(ident)
            url = self.requests.pop(ident, "")
            if method == "Network.loadingFailed" and not p.get("canceled") and not self._outside(url):
                if not url.endswith("/favicon.ico"):
                    self._note(f"Could not load {self._place(url)[:160]}: {p.get('errorText', '')}")

    def _outside(self, url: str) -> bool:
        """Notes an outside place the page wanted, which this room does not reach. That is the test's doing, not a fault."""
        parsed = urlparse(url)
        if not parsed.hostname or parsed.scheme not in ("http", "https", "ws", "wss") or parsed.netloc == urlparse(self.origin).netloc:
            return False
        if parsed.scheme == "https" and parsed.hostname in LIBRARY_HOSTS:
            return False
        self.refused.add(parsed.netloc[:120])
        self._note(f"The page tried to reach {parsed.netloc[:120]}, which is switched off in this test")
        return True

    def ask(self, expression: str):
        """Asks the watching script, never the page itself."""
        until = time.monotonic() + 5
        while self.world is None and time.monotonic() < until:
            time.sleep(0.05)
        got = self.call("Runtime.evaluate", {"expression": expression, "returnByValue": True, **({"contextId": self.world} if self.world else {})})
        if "exceptionDetails" in got:
            raise TryoutError("The page could not be read.")
        return (got.get("result") or {}).get("value")

    # ------------------------------------------------------------------ what a person does
    def _go(self, url: str) -> None:
        self.busy.clear()
        self.call("Page.navigate", {"url": url}, timeout=20)
        self.settle()

    def settle(self, least: float = 0.35, most: float = 4.0) -> None:
        """Waits until the page has stopped loading, and never long."""
        start = time.monotonic()
        time.sleep(least)
        while time.monotonic() - start < most and self.busy:
            time.sleep(0.05)
        time.sleep(0.1)

    def do(self, action: dict) -> dict:
        """Does one thing. Returns the same action in a form that can be done again on a fresh page (`target` instead of a
        number), with `covered` when something lies over what was clicked. Raises TryoutError when it cannot be done."""
        what = action.get("do")
        if what not in ACTIONS:
            raise TryoutError(f"There is no action called {str(what)[:40]!r}.")
        return getattr(self, "_do_" + what)(action) or {k: v for k, v in action.items() if k != "why"}

    def _target(self, action: dict) -> tuple[int, dict]:
        aim = action.get("target")
        number = self.ask(f"jarvisRoom.find({json.dumps(aim)})") if isinstance(aim, dict) else action.get("on")
        if not isinstance(number, int) or isinstance(number, bool) or number < 1:
            raise TryoutError("That is not on the page.")
        spot = self.ask(f"jarvisRoom.at({number})")
        if not spot:
            raise TryoutError("That is not on the page any more.")
        spot["target"] = {**(aim if isinstance(aim, dict) else {}), **{k: spot[k] for k in ("role", "name", "nth")}}
        return number, spot

    def targets(self) -> list[dict]:
        """Everything that can be used on the page now, in the order of its numbers. Each says what it is called, so it can
        be found again after the numbers have moved."""
        return self.ask("jarvisRoom.targets()")

    def _press_at(self, x: float, y: float) -> None:
        for kind, buttons in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
            self.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "none" if kind == "mouseMoved" else "left",
                                                   "buttons": buttons, "clickCount": 0 if kind == "mouseMoved" else 1})

    def _do_click(self, action: dict) -> dict:
        _, spot = self._target(action)
        self._press_at(spot["x"], spot["y"])
        self.settle()
        done = {"do": "click", "target": spot["target"]}
        return {**done, "covered": spot["covered"]} if spot["covered"] else done

    def _do_click_at(self, action: dict) -> None:
        width, height = PHONE if self.size == "phone" else DESKTOP
        self._press_at(_number(action.get("x"), 0, width - 1), _number(action.get("y"), 0, height - 1))
        self.settle()

    def _do_type(self, action: dict) -> dict:
        number, spot = self._target(action)
        text = str(action.get("text") or "")[:2000]
        self._press_at(spot["x"], spot["y"])
        self.ask(f"jarvisRoom.clear({number})")
        if len(text) > 80:
            self.call("Input.insertText", {"text": text})
        elif text:
            for letter in text:
                self.call("Input.dispatchKeyEvent", {"type": "keyDown", "text": letter, "key": letter})
                self.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": letter})
        else:
            self._key("Backspace", 0)
        self.settle(0.2)
        return {"do": "type", "target": spot["target"], "text": text}

    def _key(self, key: str, hold: float) -> None:
        code, text = KEYS.get(key) or (ord(key.upper()) if key.isascii() and key.isalnum() else 0, key)
        name = " " if key == "Space" else key
        physical = key if key in KEYS else ("Key" + key.upper() if key.isascii() and key.isalpha() else "Digit" + key if key.isdigit() else "")
        both = {"key": name, "code": physical, "windowsVirtualKeyCode": code}
        self.call("Input.dispatchKeyEvent", {"type": "keyDown" if text else "rawKeyDown", **({"text": text} if text else {}), **both})
        time.sleep(hold)
        self.call("Input.dispatchKeyEvent", {"type": "keyUp", **both})

    def _do_press(self, action: dict) -> dict:
        key = str(action.get("key") or "")
        if key not in KEYS and len(key) != 1:
            raise TryoutError("That key is not one that can be pressed here.")
        hold, times = _number(action.get("ms") or 0, 0, 3000), int(_number(action.get("times") or 1, 1, 30))
        for _ in range(times):
            self._key(key, hold / 1000)
        self.settle(0.2)
        return {"do": "press", "key": key, "ms": hold, "times": times}

    def _do_select(self, action: dict) -> dict:
        number, spot = self._target(action)
        text = str(action.get("text") or "")[:200]
        if not self.ask(f"jarvisRoom.choose({number},{json.dumps(text)})"):
            raise TryoutError("That choice is not in the list.")
        self.settle()
        return {"do": "select", "target": spot["target"], "text": text}

    def _do_scroll(self, action: dict) -> None:
        width, height = PHONE if self.size == "phone" else DESKTOP
        far = height * 0.8 * (-1 if action.get("to") == "up" else 1)
        self.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": width / 2, "y": height / 2, "deltaX": 0, "deltaY": far})
        self.settle(0.4)

    def _do_wait(self, action: dict) -> None:
        time.sleep(_number(action.get("ms") or 1000, 100, 5000) / 1000)

    def _do_back(self, _action: dict) -> None:
        past = self.call("Page.getNavigationHistory")
        if past["currentIndex"] < 1 or not past["entries"][past["currentIndex"] - 1]["url"].startswith(self.origin):
            raise TryoutError("There is no earlier page to go back to.")
        self.call("Page.navigateToHistoryEntry", {"entryId": past["entries"][past["currentIndex"] - 1]["id"]})
        self.settle(0.6)

    def _do_reload(self, _action: dict) -> None:
        self.call("Page.reload")
        self.settle(0.6)

    def _do_open(self, action: dict) -> None:
        url = urljoin(self.address, str(action.get("path") or "/")[:500])
        if not url.startswith(self.origin + "/"):
            raise TryoutError("Only pages of what is being tried can be opened.")
        self._go(url)

    def _do_size(self, action: dict) -> None:
        self.size = "phone" if action.get("to") == "phone" else "desktop"
        width, height = PHONE if self.size == "phone" else DESKTOP
        self.call("Emulation.setDeviceMetricsOverride", {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": self.size == "phone"})
        self.settle(0.3)

    def _do_fresh(self, _action: dict) -> None:
        """As if somebody opened it for the first time: nothing kept from before."""
        self.call("Page.navigate", {"url": "about:blank"})
        self.call("Storage.clearDataForOrigin", {"origin": self.origin, "storageTypes": "all"})
        self._do_size({"to": "desktop"})
        self.notes.clear()
        self._go(self.address)

    # ------------------------------------------------------------------ what a person sees
    def look(self) -> dict:
        """What is on the page now, and what happened since the last look."""
        if not str(self.ask("location.href") or "").startswith(self.origin + "/"):
            self._note("That led away from what is being tried, to a place this test does not reach. The first page was opened again.")
            self._go(self.address)
        outline, facts = self.ask("jarvisRoom.outline()"), self.ask("jarvisRoom.facts()")
        for link in facts.pop("left"):
            self._note(f"A link would open another program: {link} (not opened in this test)")
        notes, self.notes = self.notes, []
        return {"where": self._place(self.ask("location.href")), "outline": outline, "notes": notes, "size": self.size, **facts}

    def picture(self) -> bytes:
        return base64.b64decode(self.call("Page.captureScreenshot", {"format": "jpeg", "quality": 70}, timeout=20)["data"])


def browser_argv(exe: str, profile: Path, pipes: str, gate_port: int, site_port: int) -> list[str]:
    """How the room's browser is started. <-loopback> takes away the browser's habit of reaching this computer's own
    addresses directly, so of those only the page being tried is reachable; the rest meet the gate, which refuses them."""
    return [exe, "--headless=new", "--remote-debugging-pipe", f"--remote-debugging-io-pipes={pipes}", f"--user-data-dir={profile}",
            f"--proxy-server=http://127.0.0.1:{gate_port}", f"--proxy-bypass-list=<-loopback>;127.0.0.1:{site_port}",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-quic",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--disable-background-networking",
            "--disable-component-update", "--disable-default-apps", "--mute-audio", "--deny-permission-prompts",
            f"--window-size={DESKTOP[0]},{DESKTOP[1]}", "about:blank"]


def _number(value, least: float, most: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise TryoutError("That needs a number.")
    return min(most, max(least, value))
