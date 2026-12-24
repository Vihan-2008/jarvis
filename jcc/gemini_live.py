"""Gemini's live connection as one of JARVIS's AIs: one open line instead of a request for every step.

An ordinary AI service is asked, answers, is asked again with the tool's report, and so on: every step is a new request
and a second or more of waiting. Google's Live API keeps one connection open for the whole conversation. What is said goes
down it, pictures of the screen go down it, and the model answers and calls JARVIS's tools over the same line, so a task
of several steps is one flowing exchange.

What JARVIS keeps, exactly as with every other AI:
- its own ears and its own voice. What was said arrives here as text, and the answer leaves as text (the service's
  written record of what it says). The model's own sound is not played. So the wake word, "was that for me", and the
  voice its owner chose all stay as they are.
- its own tools and the safety gate in front of each one: a tool the model calls is run by the same helper every AI's
  tools are run by (jcc/voice_tools.py through jcc/standin.py ToolHelper).

Pictures of the screen are sent only while live mode is on (jcc/liveview.py) and only for a request about the window in
front: that window, once before the request and once after each thing done, never a private window. A picture shows
everything in the window, its text included: more than the names of controls the other AIs are sent. With live mode off
this is an AI that hears and answers, and sees nothing.

Offered only to someone who sets JCC_GEMINI_LIVE=1 (jcc/providers.py live_trial), until it has been tried for real.

Built to Google's published description of the service ("BidiGenerateContent" over a WebSocket) and tested against a
stand-in for it. It has NOT been run against the real service: that needs the owner's own Gemini key.
"""
from __future__ import annotations

import base64
import json
import threading
import time
from collections.abc import Iterator

from jcc import wsclient
from jcc.redact import redact

URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
QUIET = 60.0            # the service silent this long in the middle of an answer: the connection is given up
IDLE = 100.0            # the service closes a line with no input for 120 s: one left idle this long is opened afresh instead
REMEMBERED = 12         # exchanges handed to a line that had to be opened afresh
ROUNDS = 24             # tools used within one request, at most


def is_live(model: str) -> bool:
    """Is this one of Gemini's live models that this connection reaches? (Not the ones that only write down or translate
    speech, and not "duplex", which Google offers through another connection only.)"""
    name = str(model or "").lower().split("/")[-1]
    return "live" in name and not any(word in name for word in ("transcribe", "translate", "duplex"))


def declarations(tools: list[dict]) -> list[dict]:
    """JARVIS's tools as this service wants them described. Each one waits for its report (BLOCKING): the model must know
    what a click did before it does the next thing."""
    out = []
    for tool in tools or []:
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else tool
        name = str(fn.get("name") or "")
        if not name:
            continue
        schema = fn.get("parameters") or fn.get("inputSchema") or {"type": "object", "properties": {}}
        out.append({"name": name, "description": str(fn.get("description") or "")[:1000], "parameters": _plain(schema), "behavior": "BLOCKING"})
    return out


def _plain(schema):
    """A JSON schema with only what the service is known to take."""
    if not isinstance(schema, dict):
        return {"type": "string"}
    kind = schema.get("type") if isinstance(schema.get("type"), str) else "object" if "properties" in schema else "string"
    out = {"type": kind}
    if schema.get("description"):
        out["description"] = str(schema["description"])[:300]
    if isinstance(schema.get("enum"), list) and kind == "string":
        out["enum"] = [str(value) for value in schema["enum"]][:60]
    if kind == "object":
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        out["properties"] = {str(name): _plain(value) for name, value in props.items()}
        wanted = [name for name in schema.get("required", []) if name in props] if isinstance(schema.get("required"), list) else []
        if wanted:
            out["required"] = wanted
    elif kind == "array":
        out["items"] = _plain(schema.get("items") or {"type": "string"})
    return out


def _event(event: dict) -> dict:
    return {"type": "stream_event", "event": event}


class LiveGemini:
    """One conversation with a live Gemini model. Looks like a Claude Code session to the assistant."""

    engine = "live"
    lean = False

    def __init__(self, cfg, model: str, system: str, ident: str, key: str, helper=None, frame=None, connect=None, url: str = URL):
        """helper(): makes the tools helper (ToolHelper). frame(): a picture of the window in front as (PNG bytes) when live
        mode is on and there is something new to show, else None. connect(url): opens the line (tests bring their own)."""
        self.cfg, self.model, self.system, self.id = cfg, str(model).split("/")[-1], system, ident
        self._key, self.make_helper, self.frame, self.url = key, helper, frame, url
        self.connect = connect or (lambda address: wsclient.Connection(address, timeout=15.0))
        self.helper, self.tools, self.line, self.spoke_at = None, None, None, 0.0
        self.talk: list[tuple] = []
        self.turns, self.used, self.signature, self.key = 0, time.time(), None, "gemini:" + self.model
        self.closed, self.lock, self.modes = False, threading.Lock(), None

    def alive(self) -> bool:
        return not self.closed

    # ------------------------------------------------------------------ the line
    def _tools(self) -> list[dict]:
        if self.tools is None:
            self.tools = []
            if self.make_helper:
                self.helper = self.make_helper()
                self.tools = declarations(self.helper.tools())
        return self.tools

    def _open(self) -> bool:
        """Make sure the line is open. Returns True when it had to be opened afresh (it then knows nothing of the talk)."""
        line = self.line
        if line is not None and line.open and time.time() - self.spoke_at < IDLE:
            return False
        self._hang_up()
        tools = self._tools()
        # (The model's reply as text where the service gives it; otherwise its sound, with the written record of it.)
        for modes in ([self.modes] if self.modes else [["AUDIO"], ["TEXT"]]):
            line = self.connect(self.url + "?key=" + self._key)
            setup = {"model": "models/" + self.model, "generationConfig": {"responseModalities": modes},
                     "systemInstruction": {"parts": [{"text": self.system}]}}
            if modes == ["AUDIO"]:
                setup["outputAudioTranscription"] = {}
            if tools:
                setup["tools"] = [{"functionDeclarations": tools}]
            try:
                line.send(json.dumps({"setup": setup}))
                answer = _read(line, 15.0)
            except (wsclient.Closed, TimeoutError):
                line.close()
                continue
            if "setupComplete" in answer:
                with self.lock:
                    if self.closed:
                        line.close()
                        raise OSError("closed")
                    self.line, self.modes, self.spoke_at = line, modes, time.time()
                return True
            line.close()
        raise OSError("Gemini did not open a live connection.")

    def _hang_up(self) -> None:
        line, self.line = self.line, None
        if line is not None:
            line.close()

    def _say(self, message: dict) -> None:
        self.line.send(json.dumps(message))
        self.spoke_at = time.time()

    def _show(self) -> bool:
        """Send a picture of the window in front, when live mode has one to show."""
        if not self.frame:
            return False
        try:
            picture = self.frame()
        except Exception:  # noqa: BLE001 - a picture that cannot be taken is simply not sent
            picture = None
        if not picture:
            return False
        self._say({"realtimeInput": {"video": {"data": base64.b64encode(picture).decode(), "mimeType": "image/png"}}})
        return True

    def _asked(self, prompt: str) -> str:
        if not self.talk:
            return prompt
        lines = []
        for asked, answered in self.talk[-REMEMBERED:]:
            lines += ["User: " + " ".join(asked.split())[:600], "You: " + " ".join(answered.split())[:600]]
        return "Earlier in this conversation (for context; already answered):\n" + "\n".join(lines) + "\n\nNow:\n" + prompt

    # ------------------------------------------------------------------ one request
    def events(self, prompt: str) -> Iterator[dict]:
        self.turns, self.used = self.turns + 1, time.time()
        try:
            fresh = self._open()
            self._show()
            self._say({"realtimeInput": {"text": self._asked(prompt) if fresh else prompt}})
        except (OSError, ValueError) as problem:
            self._hang_up()
            if not self.closed:
                yield {"type": "result", "is_error": True, "result": _why(problem, self._key), "usage": {}}
            return
        said, problem, usage, index, rounds, done = "", "", {}, 0, 0, False
        waiting = QUIET
        try:
            while True:
                data = _read(self.line, waiting)
                waiting = QUIET
                if "goAway" in data:                    # the service is about to end this line: the next request opens another
                    self.spoke_at = 0.0
                numbers = data.get("usageMetadata")
                if isinstance(numbers, dict):
                    usage = {"input": int(numbers.get("promptTokenCount") or 0), "cached": int(numbers.get("cachedContentTokenCount") or 0),
                             "output": int(numbers.get("responseTokenCount") or numbers.get("candidatesTokenCount") or 0)}
                content = data.get("serverContent") if isinstance(data.get("serverContent"), dict) else {}
                piece = str((content.get("outputTranscription") or {}).get("text") or "") if isinstance(content.get("outputTranscription"), dict) else ""
                if not piece and self.modes == ["TEXT"]:
                    parts = (content.get("modelTurn") or {}).get("parts") if isinstance(content.get("modelTurn"), dict) else None
                    piece = "".join(str(part.get("text") or "") for part in parts or [] if isinstance(part, dict) and not part.get("thought"))
                if piece:
                    said += piece
                    yield _event({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}})
                calls = (data.get("toolCall") or {}).get("functionCalls") if isinstance(data.get("toolCall"), dict) else None
                if calls:
                    answers = []
                    for call in calls:
                        if not isinstance(call, dict):
                            continue
                        name, args = str(call.get("name") or ""), call.get("args") if isinstance(call.get("args"), dict) else {}
                        index, rounds = index + 1, rounds + 1
                        yield _event({"type": "content_block_start", "index": index, "content_block": {"type": "tool_use", "name": "mcp__jarvis__" + name}})
                        yield _event({"type": "content_block_delta", "index": index, "delta": {"type": "input_json_delta", "partial_json": json.dumps(args)}})
                        yield _event({"type": "content_block_stop", "index": index})
                        if self.closed:                 # stopped: nothing more is done
                            return
                        report = self._use(name, args) if rounds <= ROUNDS else "Too many steps for one request. Stop and tell the user where things stand."
                        answers.append({"id": call.get("id"), "name": name, "response": {"result": report}})
                    if self.closed:
                        return
                    try:
                        self._say({"toolResponse": {"functionResponses": answers}})
                    except wsclient.Closed:             # (a tool that waited long for its owner can outlast the line)
                        problem = "That was carried out, but Gemini's live connection ended before it could say so. Ask again to carry on."
                        self._hang_up()
                        break
                    self._show()                        # what the screen shows now that it was done
                    waiting = QUIET
                if content.get("interrupted"):
                    problem = problem or "Gemini was interrupted."
                if content.get("turnComplete"):
                    done = True
                    break
        except TimeoutError:
            problem = "Gemini stopped answering, so its live connection was closed. Ask again to carry on."
            self._hang_up()
        except wsclient.Closed as gone:
            problem = "" if self.closed else _why(gone, self._key)
            self._hang_up()
        except (OSError, ValueError) as trouble:
            problem = _why(trouble, self._key)
            self._hang_up()
        if self.closed:
            return
        if done and (said or not problem):
            self.talk.append((prompt[-1200:], said))
            del self.talk[:-REMEMBERED]
            yield {"type": "result", "is_error": False, "result": said, "usage": usage}
            return
        yield {"type": "result", "is_error": True, "result": problem or "Gemini's live connection ended without an answer.", "usage": usage}

    def _use(self, name: str, arguments: dict) -> str:
        """Carry out one of JARVIS's tools (it asks at the gate itself) and give back its report."""
        if not self.helper:
            return "That tool is not available."
        try:
            text, _failed = self.helper.call(name, arguments)
        except OSError:
            return "JARVIS's tools stopped, so that was not done."
        return str(text)[:6000]

    def close(self) -> None:
        with self.lock:
            self.closed = True
        self._hang_up()
        helper, self.helper = self.helper, None
        if helper:
            helper.close()


def _read(line, timeout: float) -> dict:
    """The next message of the line, as the JSON it is (the service sends it as text or as bytes)."""
    while True:
        raw = line.receive(timeout)
        try:
            data = json.loads(raw if isinstance(raw, str) else bytes(raw).decode("utf-8", "replace"))
        except ValueError:
            continue
        if isinstance(data, dict):
            return data


def _why(problem, key: str) -> str:
    """The reason, in words for the owner, and never with the key in it."""
    text = redact(str(problem)).replace(key, "[key]") if key else redact(str(problem))
    low = text.lower()
    if "api key" in low or "permission" in low or "unauthenticated" in low or "401" in low or "403" in low:
        return "Gemini did not accept the key. Check it in Settings, AI models & accounts."
    if "quota" in low or "resource_exhausted" in low or "429" in low or "1011" in low:
        return "Gemini's allowance for live conversations is used up for now. " + text[:160]
    return "Gemini's live connection could not be used: " + text[:200]
