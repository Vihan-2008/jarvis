"""The card JARVIS shows: an answer about what is on the screen, or an email it has drafted.

One card at a time, the latest. In Talk it is a panel, in the chat a card, and over other programs it is in the capsule
(jcc/static/nova-cards.js draws all three; jcc/glance.py keeps the capsule up while there is one). It is held here and
nowhere else: nothing on it is saved, and the answer itself is in the chat as always.

A draft is sent only when its owner presses Send, says "send it", or says yes to the question that shows the same words.
What goes out is what the card holds at that moment, through the very routes send_email uses, once.
"""
from __future__ import annotations

import re
import secrets
import threading
import time

from jcc import system
from jcc.redact import redact

LONG = 24_000                    # the most an answer's working may hold
FIELDS = {"to": 600, "cc": 600, "bcc": 600, "subject": 300, "body": 6000}
WRITING, SENDING, SENT, UNSURE = "writing", "sending", "sent", "unsure"
# Looking at the screen, and moving about in it to see more. Anything else done in another program is work, not an answer.
LOOKS = frozenset({"see_screen", "read_window"})
AROUND = LOOKS | {"list_controls", "scroll", "focus_window", "point_at"}
_WELL = r"(?:(?:ok|okay|yes|yeah|yep|yup|great|perfect|good|nice|cool|looks good|looks great|that'?s (?:good|fine|great|perfect)|go ahead)[, ]+(?:and )?)*"
SEND = re.compile(_WELL + r"(?:(?:please|now|just|you can) )*send (?:it|that|this|(?:the|that|this|my) (?:e-?mail|mail|message|draft))(?: (?:now|off|please|then|to (?:him|her|them)))*")
DROP = re.compile(r"(?:(?:please|just) )*(?:(?:discard|scrap|throw away|bin) (?:it|that|this)|(?:discard|delete|scrap|throw away|bin|cancel) (?:the|that|this|my) (?:e-?mail|mail|message|draft))(?: please)?")

SHOW = re.compile(r"(?:please )?(?:(?:show|give|get) (?:me )?|open |bring back |bring up |pull up )(?:back )?(?:the|that|this|my) (?:(?:e-?mail|mail|message) )?(?:draft|e-?mail draft|e-?mail|mail)(?: (?:again|back|please))*")


def split(text: str) -> tuple[str, str]:
    """An answer as (the short answer, the working under it): its first paragraph, and the rest."""
    first, _, rest = str(text or "").strip().partition("\n\n")
    if re.match(r"\s*(?:[-*]|\d+[.)])\s", first):            # (it begins with a list: all of it is the answer)
        return "", str(text).strip()
    return first.strip(), rest.strip()


def choices(cfg, titles=()) -> list[dict]:
    """Every account a draft can go out from now: {"way", "label"}."""
    from jcc import mailer, online, outlook
    from jcc.assistant import settings
    smtp = mailer.status(cfg)
    found = mailer.ways(bool(smtp["connected"]), online.connected(cfg), online.address(cfg), settings(cfg)["mail"], titles, smtp["address"],
                        outlook=outlook.ticked(cfg) if outlook.settings(cfg)["on"] else [])
    if system.kind() == "mac" and mailer.apple_mail():       # the Mail app holds accounts of its own: each is a choice
        from jcc import macmail
        try:
            mine = macmail.accounts()
        except macmail.Problem:
            mine = []
        found = [row for way, label in found for row in ([("app:" + one, f"Mail on this Mac ({one})") for one in mine] if way == "app" and mine else [(way, label)])]
    return [{"way": way, "label": label[0].upper() + label[1:]} for way, label in found]


def chosen(cfg, using: str, found: list[dict], titles=()) -> str:
    """The account its owner named, or the only one there is; "" when they have still to choose."""
    if len(found) == 1:
        return found[0]["way"]
    said = " ".join(str(using or "").split())
    if not said:
        return ""
    from jcc import mailer, online, outlook
    from jcc.assistant import settings
    smtp = mailer.status(cfg)
    way = mailer.choose(said, bool(smtp["connected"]), settings(cfg)["mail"], titles, online=online.connected(cfg), address=online.address(cfg),
                        smtp_address=smtp["address"], outlook=outlook.ticked(cfg) if outlook.settings(cfg)["on"] else [])
    if any(row["way"] == way for row in found):
        return way
    named = [row["way"] for row in found if row["way"].startswith("app:") and said.lower() in row["way"]]
    return named[0] if len(named) == 1 else ""


def clean(fields: dict) -> dict:
    """The parts of a message as they are kept: text of a sane length, the addresses and the subject on one line."""
    kept = {}
    for name, most in FIELDS.items():
        if name in fields and fields[name] is not None:
            text = str(fields[name]).replace("\r\n", "\n").replace("\x00", "")
            kept[name] = (text if name == "body" else " ".join(text.split()))[:most]
    return kept


class Cards:
    def __init__(self, cfg, emit, toolbox=None, titles=None, clock=time.time):
        self.cfg, self.emit, self.clock = cfg, emit, clock
        self.lock = threading.RLock()
        self.card: dict | None = None
        self.kept: list[tuple[dict, float]] = []    # drafts not sent yet that another card came over: they come back after it
        self.shown_at = 0.0                      # when the card came up, for the capsule (jcc/glance.py)
        self.perform = None                      # the app's own way to carry out send_email (jcc/gui.py), given by it
        self.showing = lambda: None              # told when a card comes up (the capsule may have to)
        self.leaving = lambda chat, fields: None   # told as an email starts to go out, so that it is never sent twice (jcc/carry.py)
        self.pressing = lambda: None             # told before a mail program is pressed in (the capsule steps aside)
        self._toolbox, self._titles = toolbox, titles

    # ------------------------------------------------------------------ what the windows are given
    def view(self) -> dict | None:
        with self.lock:
            return self._public() if self.card else None

    def _public(self) -> dict:
        card = {key: value for key, value in self.card.items() if not key.startswith("_")}
        if card["kind"] == "email":
            card["missing"] = self._missing()
        elif self.kept:
            card["draft"] = True                 # (its window says that a draft waits behind it)
        return card

    def _tell(self, by: str = "") -> dict:
        shown = self._public()
        self.emit("card", card=shown, by=by)
        return shown

    def _put(self, card: dict) -> dict:
        with self.lock:
            if self.card and self.card["kind"] == "email" and self.card["state"] == WRITING:
                self.kept = [*self.kept, (self.card, self.shown_at)][-4:]
            self.card, self.shown_at = {"id": secrets.token_hex(6), "v": 1, **card}, self.clock()
            shown = self._tell()
        self.showing()
        return shown

    def _this(self, ident: str) -> dict:
        if not self.card or self.card["id"] != str(ident):
            raise ValueError("That card is not up any more.")
        return self.card

    def close(self, ident: str = "") -> None:
        """Put away. A draft that was not sent is gone with it: its window asks for that by its own button."""
        with self.lock:
            if self.card and (not ident or self.card["id"] == ident) and self.card.get("state") != SENDING:
                gone, self.card = self.card, None
                self.emit("card", card=None, id=gone["id"])
                if self.kept:                    # (with the time it had: it does not come up by itself over other programs)
                    self.card, self.shown_at = self.kept.pop()
                    self.card["v"] += 1
                    self._tell()

    def open(self, ident: str) -> dict:
        with self.lock:
            self._this(ident)
            shown = self._public()
        self.emit("card", card=shown, open=True, by="")
        return shown

    # ------------------------------------------------------------------ answers
    def answer(self, chat: str, question: str, short: str, working: str = "", made: bool = False) -> dict:
        """made: put together for the card (show_answer), so it is more than the reply in the chat says."""
        return self._put({"kind": "answer", "chat": chat, "question": redact(" ".join(str(question).split()))[:300], "answer": redact(str(short).strip())[:2000],
                          "working": redact(str(working).strip())[:LONG], "made": bool(made)})

    def finished(self, turn, status: str, content: str) -> None:
        """A request has ended. One that looked at the screen and only answered gets its answer on the card."""
        if status != "done" or not getattr(turn, "looked", False) or getattr(turn, "worked", False) or getattr(turn, "carded", False):
            return
        short, working = split(content)
        if short or working:
            self.answer(turn.chat, turn.text, short, working)

    # ------------------------------------------------------------------ an email
    def _missing(self) -> str:
        """What has still to be filled in before it can go, in words for the card ("" when nothing is)."""
        from jcc import mailer
        card = self.card
        if not card["to"]:
            return "Add who it goes to."
        for name, label in (("to", "To"), ("cc", "Cc"), ("bcc", "Bcc")):
            try:
                if card[name]:
                    mailer.recipients(card[name])
            except ValueError:
                return f"Check the address in {label}."
        if not card["body"].strip():
            return "The message is empty."
        if not card["way"]:
            return "Choose the account it goes from." if card["ways"] else "No email account can be used yet."
        if (card["cc"] or card["bcc"]) and card["way"].startswith("app:"):
            return "The Mail app cannot be given Cc or Bcc from here. Take them out, or choose another account."
        return ""

    def _windows(self) -> list[str]:
        if self._titles:
            return self._titles()
        from jcc import winctl
        try:
            return [row["title"] for row in winctl.windows()]
        except Exception:  # noqa: BLE001 - which windows are open only adds "Gmail in your browser" to the accounts
            return []

    def draft(self, chat: str, using: str = "", **fields) -> dict:
        """Write a draft, or change the one that is up: what is not named stays as the card has it."""
        given = clean(fields)
        titles = self._windows()
        found = choices(self.cfg, titles)
        with self.lock:
            up = self.card if self.card and self.card["kind"] == "email" and self.card["chat"] == chat and self.card["state"] == WRITING else None
            if up:
                up.update(given, v=up["v"] + 1, ways=found, note="")
                if using or up["way"] not in [row["way"] for row in found]:
                    up["way"] = chosen(self.cfg, using, found, titles)
                self.shown_at = self.clock()
                shown = self._tell()
            else:
                if self.card and self.card.get("state") == SENDING:
                    raise ValueError("The last email is still being sent. Wait for that first.")
                shown = self._put({"kind": "email", "chat": chat, **{name: "" for name in FIELDS}, **given, "ways": found,
                                   "way": chosen(self.cfg, using, found, titles), "state": WRITING, "note": ""})
        if up:
            self.showing()
        return shown

    def writing(self, chat: str = "") -> dict | None:
        """The draft that is up and not sent (in this chat)."""
        with self.lock:
            card = self.card
            return dict(card) if card and card["kind"] == "email" and card["state"] == WRITING and (not chat or card["chat"] == chat) else None

    def edit(self, ident: str, fields: dict, by: str = "") -> dict:
        """Its owner changed the card. Only a window calls this."""
        with self.lock:
            behind = next((kept for kept, _ in self.kept if kept["id"] == str(ident)), None)
            card = behind or self._this(ident)
            if card["kind"] != "email" or card["state"] != WRITING:
                raise ValueError("That email can no longer be changed.")
            changed = clean(fields if isinstance(fields, dict) else {})
            if "way" in (fields or {}):
                if fields["way"] and fields["way"] not in [row["way"] for row in card["ways"]]:
                    raise ValueError("That account is not one of the choices.")
                changed["way"] = str(fields["way"] or "")
            if any(card[name] != value for name, value in changed.items()):
                card.update(changed, v=card["v"] + 1, note="")
                if not behind:                   # (the last letters typed before another card came over it)
                    return self._tell(by)
            return self._public()

    def send(self, ident: str, fields: dict | None = None, v: int | None = None, by: str = "", wait: bool = False) -> dict:
        """Its owner pressed Send (fields: exactly what the window shows), said "send it", or said yes to version v of it."""
        with self.lock:
            card = self._this(ident)
            if card["kind"] != "email" or card["state"] != WRITING:
                raise ValueError("That email has already been dealt with.")
            if v is not None and card["v"] != v:
                raise ValueError("The email was changed in the meantime, so it was not sent.")
            if fields is not None:
                self.edit(ident, fields, by)
            missing = self._missing()
            if missing:
                raise ValueError(missing)
            card["state"], card["note"] = SENDING, ""
            frozen = {name: card[name] for name in (*FIELDS, "way", "id")}
            frozen["label"] = next(row["label"] for row in card["ways"] if row["way"] == card["way"])
            shown, chat = self._tell(), card["chat"]
        self.leaving(chat, {name: frozen[name] for name in FIELDS})
        if wait:
            self._go(frozen)
            return self.view() or shown
        threading.Thread(target=self._go, args=(frozen,), daemon=True, name="send-email").start()
        return shown

    def _service(self, frozen: dict):
        """What the email tools ask the app for, answered for this one message and nothing else: its owner has said yes to
        exactly these words, so nothing else may go through, and the same thing is not asked twice."""
        permits: dict[str, dict] = {}

        def serve(op: str, body: dict) -> dict:
            if op == "gate":
                tool, args = body.get("tool"), body.get("args") or {}
                same = all(str(args.get(name) or "") == frozen[name] for name in FIELDS)
                if tool not in ("write_email", "send_email") or not same:
                    return {"ok": False, "reason": "That is not the email on the card, so it was not sent."}
                permit = secrets.token_urlsafe(12)
                permits[permit] = dict(args)
                return {"ok": True, "permit": permit}
            if op == "do":
                args = permits.pop(str(body.get("permit") or ""), None)
                if args is None or not self.perform:
                    raise ValueError("That was not approved, so it was not done.")
                return self.perform("send_email", args, None)
            return {"turn": "card-" + frozen["id"]} if op == "turn" else {}
        return serve

    def _go(self, frozen: dict) -> None:
        from jcc import mailer
        from jcc.voice_tools import Refused, Toolbox
        try:
            for name in ("to", "cc", "bcc"):
                frozen[name] = ", ".join(mailer.recipients(frozen[name])) if frozen[name] else ""
            box = (self._toolbox or Toolbox)(service=self._service(frozen))
            box.state_dir = self.cfg.state_dir / "cards"          # (an old "stop everything" does not hold back what was asked for after it)
            way, _, account = frozen["way"].partition(":") if frozen["way"].startswith("app:") else (frozen["way"], "", "")
            if way in ("app", "gmail"):
                self.pressing()
            report = str(box.send_by(way, frozen["label"], frozen["to"], frozen["subject"], frozen["body"], account, frozen["cc"], frozen["bcc"]))
        except (Refused, ValueError) as problem:
            report = "NOT sent. " + str(problem)
        except Exception as problem:  # noqa: BLE001 - what went wrong part of the way through may have come after it was sent
            report = "NOT confirmed. " + type(problem).__name__
        state, note, said = outcome(report, frozen)
        with self.lock:
            if not self.card or self.card["id"] != frozen["id"]:
                return
            self.card.update(state=state, note=note, v=self.card["v"] + 1)
            self.shown_at = self.clock()
            self._tell()
        self.emit("notice", kind="mail", text=said)

    # ------------------------------------------------------------------ said out loud
    def order(self, said: str) -> str:
        """ "send", "discard" or "show" when these words are plainly that and a draft is up; else ""."""
        if not self.writing():
            return ""
        return "send" if SEND.fullmatch(said) else "discard" if DROP.fullmatch(said) else "show" if SHOW.fullmatch(said) else ""


def outcome(report: str, frozen: dict) -> tuple[str, str, str]:
    """What the email tool reported, as (state, the line on the card, what is said). Only a report that begins with "Sent"
    counts as sent; one that is not sure is never offered to be sent again."""
    report = " ".join(str(report).split())
    if report.startswith("Sent, but"):
        return UNSURE, report, "The email was sent, but not to everyone on it. The card says who was left out."
    if report.startswith("Sent"):
        return SENT, "Sent from " + frozen["label"][0].lower() + frozen["label"][1:] + ".", "The email to " + frozen["to"] + " was sent."
    if re.match(r"NOT confirmed|Send was pressed", report):
        return UNSURE, "It may have been sent, but that could not be confirmed. Look in the Sent folder before sending it again.", \
            "I could not confirm that the email was sent. Please look in your Sent folder."
    # (What the tool says is written for the assistant: only the reason in it is for the owner.)
    why = re.sub(r"^NOT sent(?: yet)?\.\s*|\b(?:Nothing was sent|Do not try another account unless the user asks|Never call it sent|Ask the user [^.]*|Tell the user [^.]*|"
                 r"Ask them [^.]*|Do not choose for them|NOT sent)\b\.?", "", report).strip()
    return WRITING, "Not sent. " + (re.sub(r"[.\s]+$", "", why) + "." if why else "It did not work."), "The email was not sent. The card says why."
