"""A stand-in for Google's Gemini service, as strict as the real one (ai.google.dev/gemini-api/docs/openai, read December 2026).

It turns down, with the same kind of 400, what Google turns down: a tool call sent back without the signature it came with,
a tool call left without its report, too little thinking for a model that does not allow it, and a tool whose details are not
described. Its answers arrive as Google's do: tool calls without an "index", and a limit that counts the thinking too.
"""
from __future__ import annotations

import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KEY = "AIzaSyFAKEgeminiKEY_1234567890abcdefgh"
MODELS = ["models/gemini-2.5-flash", "models/gemini-2.5-flash-lite", "models/gemini-3.1-flash-lite", "models/gemini-3.5-flash-lite", "models/gemini-3.6-flash",
          "models/gemini-3.8-flash", "models/gemini-4-carbon", "models/gemini-4-hydrogen", "models/gemini-4-neon", "models/gemini-flash-latest",
          "models/gemini-flash-lite-latest", "models/gemini-helium", "models/gemini-live-1", "models/gemini-omni-1.2-flash", "models/gemini-embedding-2",
          "models/gemini-decision-2", "models/genie-4"]
MINIMAL = ("flash-lite", "helium", "gemini-3.6-flash")
THOUGHT = 1200                       # tokens it thinks before it says anything


def undescribed(schema: dict) -> bool:
    """Is there an object anywhere in it that does not say what it holds?"""
    if schema.get("type") == "object" and not schema.get("properties"):
        return True
    return any(undescribed(value) for value in [*(schema.get("properties") or {}).values(), *([schema["items"]] if isinstance(schema.get("items"), dict) else [])])


class FakeGoogle:
    def __init__(self, reply=None):
        """reply(messages) -> what to answer: a list of words and of tool calls (("name", {details}))."""
        self.reply, self.replies, self.seen, self.refused, self.signed = reply, [], [], [], {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send(self, status: int, body, kind="application/json"):
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def no(self, message: str):
                outer.refused.append(message)
                self.send(400, [{"error": {"code": 400, "message": message, "status": "INVALID_ARGUMENT"}}])

            def do_GET(self):
                self.send(200, {"object": "list", "data": [{"id": name, "object": "model"} for name in MODELS]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                outer.seen.append(body)
                if self.headers.get("Authorization") != "Bearer " + KEY:
                    return self.no("Please pass a valid API key")
                wrong = outer.wrong(body)
                if wrong:
                    return self.no(wrong)
                self.send(200, outer.answer(body), "text/event-stream")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_address[1]}/v1beta/openai"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def wrong(self, body: dict) -> str:
        model, messages = body["model"], body["messages"]
        if body.get("reasoning_effort") == "minimal" and not any(name in model for name in MINIMAL):
            return "Thinking level MINIMAL is not supported for this model."
        for tool in body.get("tools") or []:
            if "parameters" in tool["function"] and undescribed(tool["function"]["parameters"]):
                return f"{tool['function']['name']}: parameters.properties: should be non-empty for OBJECT type"
        asked = max((i for i, m in enumerate(messages) if m["role"] == "user"), default=-1)
        if asked < 0:
            return "contents are required"
        waiting: set[str] = set()
        for place, message in enumerate(messages):
            if message["role"] == "tool":
                if message["tool_call_id"] not in waiting:
                    return "Function response without a function call"
                waiting.discard(message["tool_call_id"])
                continue
            if waiting:
                return "The number of function response parts must equal the number of function call parts of the function call turn."
            calls = message.get("tool_calls") or []
            if calls and messages[place - 1]["role"] not in ("user", "tool"):
                return "A function call turn must come immediately after a user turn or after a function response turn."
            waiting = {call["id"] for call in calls}
            given = ((calls[0].get("extra_content") or {}).get("google") or {}).get("thought_signature") if calls else None
            if calls and place > asked and (not given or given != self.signed.get(calls[0]["id"])):
                return f"Function call {calls[0]['function']['name']} is missing a thought_signature in functionCall parts."
        return "The last function call has no response" if waiting else ""

    def answer(self, body: dict) -> bytes:
        rows: list[dict] = []
        parts = self.replies.pop(0) if self.replies else self.reply(body["messages"]) if self.reply else ["Okay."]
        usage = {"prompt_tokens": 900, "completion_tokens": 40, "total_tokens": 940}
        if body["max_tokens"] <= THOUGHT:
            rows.append({"choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": "length"}]})
            parts = []
        first = True
        for part in parts:
            if isinstance(part, str):
                rows += [{"choices": [{"index": 0, "delta": {"role": "assistant", "content": word}}]} for word in re.findall(r"\S+\s*|\s+", part)]
                continue
            ident = f"function-call-{len(self.signed) + 1}"
            self.signed[ident] = "c2lnbmVk" + ident if first else ""
            call = {"id": ident, "type": "function", "function": {"name": part[0], "arguments": json.dumps(part[1])}}
            if first:                                       # (only the first of several asked for together is signed)
                call = {"extra_content": {"google": {"thought_signature": self.signed[ident]}}, **call}
            first = False
            rows.append({"choices": [{"index": 0, "delta": {"role": "assistant", "tool_calls": [call]}}]})
        if parts:
            rows.append({"choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": "stop" if first else "tool_calls"}], "usage": usage})
        return ("".join("data: " + json.dumps(row) + "\n\n" for row in rows) + "data: [DONE]\n\n").encode()
