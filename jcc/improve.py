"""How JARVIS gets better the more it is used, without training a model and without asking one anything extra.

What it notices, only from what the owner said and did themselves:

1. Lessons. The owner corrects an answer ("no, in the Spotify app"). What was asked, the correction and what then worked are
   kept, and the one or two that fit go along with a later request that is like it. A lesson that keeps not helping is dropped.
2. The right model sooner. When the quick model needs correcting often for one kind of request, that kind starts on the
   stronger one. The evidence is forgotten after 30 days, so the quick model is tried again.
3. Shortcuts. The same words that led to the same single, harmless action three times are done at once, with no AI.
4. Its own speed. The model kept ready between requests is the one this owner's requests really go to.

Where it is: one file, learned/learned.sqlite3 in the JARVIS state folder. This module opens no connection and nothing here is
copied to cloud memory, Hindsight, the vault or a phone. A lesson that fits a request does go to the AI that answers it,
as part of the message (Assistant._compose), and the Learning page says so.

What it never learns from: a phone, talk that was not plainly said to JARVIS or was heard over other sound, attachments, long pasted text. Deleting a
chat deletes what was learned in it.
From a chat that has read outside content only the owner's own words are kept, never what was done there: a web page or
an email must not be able to teach JARVIS anything. A lesson is a hint: every action still goes through jcc/policy.py.
"""
from __future__ import annotations

import json
import queue
import re
import sqlite3
import threading
import time

from jcc.redact import redact
from jcc.vault import atomic_write, read_json

DAY = 86400.0
KEEP = 90 * DAY                # the record of how answers went is kept this long
RECENT = 30 * DAY              # what decides which model is used
REPLY_WITHIN = 600.0           # a correction this soon after an answer is about that answer
AGAIN_WITHIN = 120.0           # the same words this soon in one chat: the last answer did not do it
MOST_TEXT = 240                # a longer message is not a request to learn from (pasted text, a document)
MOST_LESSONS = 300
MOST_HINT = 450                # characters: all that is ever added to a message (about 110 tokens; most add about 50)
MOST_SHORTCUTS = 100
SHORTCUT_AFTER = 3             # the same words, the same action, this often
FIT = 0.42                     # how alike a request must be for a lesson to go with it
FIT_QUICK = 0.50               # ...and for an instant command to be left to the AI because of a lesson
MIN_TURNS = 6                  # answers of one kind before the model for it is changed
MIN_WRONG = 3
WRONG_SHARE = 0.34

# The owner says the last answer was wrong. "No" alone may answer a question JARVIS asked, so after one only the plain ones count.
_PLAINLY = (r"\bi (?:said|told you|asked (?:you )?(?:for|to))\b|\bi meant\b|\bthat(?:'?s| is| was) (?:not|wrong)\b|\bthat isn'?t (?:it|right|what)\b|\bnot what i\b|"
            r"\bwrong (?:one|app|song|account|person|file|window|site|page|answer)\b|^\W*wrong\b|\byou (?:didn'?t|got (?:it|that) wrong|misunderstood)\b")
CORRECTS = re.compile(_PLAINLY + r"|^\W*(?:no|nope|nah)\b(?![\s,.!]+(?:idea|worries|problem|thanks|thank|rush|need|way|more|one|matter|doubt|great|good|perfect|ok|okay|nothing|never ?mind|"
                      r"(?:that|it|this)(?:'?s| is) (?:all|it|fine|good|great|ok|okay|perfect|right|cool))\b)(?=[\s,.!]*\S)|"
                      r"^\W*(?:actually[\s,]+(?:no|not|i (?:meant|want(?:ed)?)|in|on|with|use|make)|instead)\b|^\W*not (?:that|there|this|in|on|the)\b|"
                      r"^\W*not (?!(?:sure|bad|now|yet|really|too|much|today|tonight|at all|necessarily|right now|a (?:problem|bad|chance))\b)[^,.!?;]{2,40},\s*\S", re.I)      # ("not OneNote, open Joplin")
PLAINLY = re.compile(_PLAINLY, re.I)
_BARE = re.compile(r"\b(?:no|nope|nah|wrong|jarvis|please|that|thats|that's|is|was|it|not|right|you|didn't|didnt|again|try|the|stop)\b|[^\w\s]", re.I)
THANKS = re.compile(r"^\W*(?:thanks|thank you|perfect|great|nice(?: one)?|good (?:job|one)|exactly|that'?s (?:it|right|perfect|better)|yes that'?s it|awesome|brilliant)\b", re.I)
# Words whose meaning depends on the moment: such a request can never become a shortcut.
_MOMENT = re.compile(r"\b(?:it|that|this|there|these|those|them|him|her|same|another|other|next|previous|last|latest|newest|first|second|third|one|again|"
                     r"today|tonight|tomorrow|yesterday|now|new|random|something|anything|some|any|different|more|back|here|then|and)\b", re.I)
_FAILED = re.compile(r"\b(?:could ?n'?t|could not|can'?t|cannot|did ?n'?t|not (?:able|found|installed|playing|allowed)|unable|failed|no (?:app|song|site|page|results?)|sorry|unfortunately)\b", re.I)
_SECRETIVE = re.compile(r"password|passcode|\bpin\b|\botp\b|api key|\btoken\b|card number|\bcvv\b|\b\d[\d -]{10,}\d\b|\[redacted", re.I)
_SHORTCUT_TOOLS = ("open_app", "open_website", "play_music")

KINDS = (("email", re.compile(r"\be-?mails?\b|\bmails?\b|\binbox\b|\bgmail\b|\boutlook\b", re.I)),
         ("calendar and reminders", re.compile(r"\bcalendar\b|\bmeetings?\b|\bappointments?\b|\bremind(?:er|ers)?\b|\btimers?\b|\bschedule\b", re.I)),
         ("films and videos", re.compile(r"\b(?:film|movie|episode|season|netflix|youtube|hotstar|prime video|videos?|watch)\b", re.I)),
         ("music", re.compile(r"\b(?:music|songs?|spotify|playlist|album|artist)\b|^\W*(?:(?:hey )?jarvis\W+)?(?:play|put on)\b", re.I)),
         ("schoolwork", re.compile(r"\b(?:homework|assignments?|worksheet|classroom|quiz|exam|revision)\b", re.I)),
         ("writing", re.compile(r"\b(?:write|draft|rewrite|proofread|essay|letter|poem|speech|summari[sz]e|translate)\b", re.I)),
         ("sums and reasoning", re.compile(r"\b(?:solve|calculate|work out|prove|equation|how many|how much|explain|compare|why)\b", re.I)),
         ("files", re.compile(r"\b(?:files?|folders?|downloads?|documents?|pdf|desktop)\b", re.I)),
         ("apps and windows", re.compile(r"^\W*(?:(?:hey )?jarvis\W+)?(?:open|close|switch|go to|show|click|press|scroll|move|type|start|minimi[sz]e)\b", re.I)))


def kind_of(text: str) -> str:
    """What kind of request this is, by plain words ("email", "music", ...)."""
    text = str(text)[:400]
    return next((name for name, pattern in KINDS if pattern.search(text)), "questions")


def _plain(text: str, most: int = MOST_TEXT) -> str:
    return redact(" ".join(str(text or "").split()))[:most].strip()


def corrects(text: str, asked_back: bool = False) -> bool:
    """Whether this message says that the last answer was wrong. asked_back: that answer ended in a question."""
    return bool((PLAINLY if asked_back else CORRECTS).search(str(text)))


def says_something(text: str) -> bool:
    """A correction with something to learn in it, not only "no" or "that's wrong"."""
    return len(re.findall(r"\w{2,}", _BARE.sub(" ", str(text)))) >= 2


# ---------------------------------------------------------------------- the owner's switch
def _switch(cfg):
    return cfg.state_dir / "learned" / "settings.json"


def is_on(cfg) -> bool:
    saved = read_json(_switch(cfg), {})
    return not (isinstance(saved, dict) and saved.get("on") is False)


# ---------------------------------------------------------------------- where it is kept
class Store:
    """learned.sqlite3. Everything readable is in here and nowhere else; what is deleted is overwritten in the file."""

    def __init__(self, cfg):
        self.path = cfg.state_dir / "learned" / "learned.sqlite3"

    def _open(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("pragma secure_delete=on")
        db.executescript(
            "create table if not exists answers (id text primary key, at real, chat text, kind text, brain text, spoken int, seconds real, first real,"
            " steps int, wrong int default 0, good int default 0, lessons text default '[]');"
            "create index if not exists answers_at on answers (at);"
            "create table if not exists lessons (id integer primary key autoincrement, at real, chat text, kind text, asked text, said text, worked text,"
            " instant int default 0, used int default 0, missed int default 0, last real default 0, edited int default 0);"
            "create table if not exists habits (phrase text, action text, at real, count int, chats text default '', primary key (phrase, action));"
            "create table if not exists shortcuts (phrase text primary key, action text, at real, used int default 0, last real default 0, off int default 0, chats text default '');")
        return db

    def read(self, sql: str, args=()) -> list[dict]:
        if not self.path.is_file():
            return []
        db = self._open()
        try:
            return [dict(row) for row in db.execute(sql, args)]
        finally:
            db.close()

    def write(self, *steps) -> int:
        """Each step is (sql, args), all or none. Returns the id of the last new row."""
        db = self._open()
        try:
            with db:
                last = 0
                for sql, args in steps:
                    last = db.execute(sql, args).lastrowid or last
            return last
        finally:
            db.close()

    def erase(self) -> None:
        if self.path.is_file():
            self.write(*[(f"delete from {table}", ()) for table in ("answers", "lessons", "habits", "shortcuts")])
            db = self._open()
            try:
                db.execute("vacuum")
            finally:
                db.close()


class Improver:
    """What one running JARVIS has learned. Reading is from memory, so a request never waits; writing is done behind it."""

    def __init__(self, cfg):
        self.cfg, self.store = cfg, Store(cfg)
        self.lock = threading.RLock()
        self.last: dict[str, dict] = {}         # chat -> its last answer, until the owner has reacted to it
        self.pending: dict[str, dict] = {}      # chat -> a correction being worked on: it becomes a lesson when that works
        self.again: set[str] = set()            # chats where the last thing said is being asked again
        self.erased = 0.0                       # answers begun before this moment are not recorded any more
        self._queue: queue.Queue = queue.Queue()
        self._thread = None
        self._index = None
        self._load()

    # ------------------------------------------------------------------ behind the scenes
    def _load(self) -> None:
        now = time.time()
        with self.lock:
            self._index = None
            self._ups, self._counts, self._ups_at = {}, {}, 0.0
            self.lessons, self.shortcuts, self.on = [], {}, is_on(self.cfg)
            try:
                self.lessons = self.store.read("select * from lessons order by at")
                self.shortcuts = {row["phrase"]: {**row, "action": action} for row in self.store.read("select * from shortcuts") if (action := safe_action(row["action"]))}
                self._measure(now)
            except (sqlite3.Error, OSError, ValueError):
                pass                             # (a file that cannot be read teaches nothing; it never stops an answer)

    def _later(self, work) -> None:
        """Do this in the background, in order. A disk that is full or slow must never hold up or break an answer."""
        with self.lock:
            self._queue.put(work)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._work, daemon=True, name="improve-save")
                self._thread.start()

    def _work(self) -> None:
        while True:
            work = self._queue.get()
            try:
                if self.cfg.state_dir.parent.is_dir():   # (never made again after it was all removed)
                    work()
            except (sqlite3.Error, OSError, ValueError):
                pass
            finally:
                self._queue.task_done()

    def settle(self, most: float = 10.0) -> None:
        """Wait until everything noticed so far is saved (or this many seconds)."""
        done = threading.Event()
        self._later(done.set)
        done.wait(most)

    def close(self) -> None:
        self._sweep(everything=True)
        self.settle(2.0)

    def _sweep(self, everything: bool = False, moved_on: bool = False, chat: str | None = None) -> None:
        """Corrections that were followed by silence worked: they become lessons too. moved_on: the owner is now talking in
        `chat` (None: a new one), so what they corrected in another counts there at once. That one stays open to a second "no"."""
        with self.lock:
            now = time.time()
            for other, waiting in list(self.pending.items()):
                if not waiting["answered"]:
                    continue
                over = everything or now - waiting["answered"] > REPLY_WITHIN
                if over:
                    self.pending.pop(other)
                if (over or moved_on and other != chat) and not (self.last.get(other) or {}).get("counted"):
                    self._learn(waiting)

    def _measure(self, now: float) -> None:
        """Which kinds need the stronger model, and how much each model is used. (From the last 30 days.)"""
        rows = self.store.read("select kind, brain, count(*) n, sum(wrong) wrong from answers where at > ? group by kind, brain", (now - RECENT,))
        seen = {(row["kind"], row["brain"]): (row["n"], row["wrong"] or 0) for row in rows}
        ups = {}
        for (kind, brain), (n, wrong) in seen.items():
            if brain != "claude:haiku" or n < MIN_TURNS or wrong < MIN_WRONG or wrong / n < WRONG_SHARE:
                continue
            better, missed = seen.get((kind, "claude:sonnet"), (0, 0))
            if better >= MIN_TURNS and missed / better >= wrong / n:
                continue                         # (the stronger one does no better at this: nothing is gained by it)
            ups[kind] = {"n": n, "wrong": wrong}
        counts: dict[str, int] = {}
        for (_, brain), (n, _wrong) in seen.items():
            counts[brain] = counts.get(brain, 0) + n
        with self.lock:
            self._ups, self._counts, self._ups_at = ups, counts, now

    # ------------------------------------------------------------------ what was said, before it is answered
    def heard(self, chat: str | None, text: str, trusted: bool = True) -> None:
        """The owner's next message in this chat: does it say how the last answer was? trusted: they typed or said it
        themselves here (not a phone, not overheard, nothing attached)."""
        if not self.on or not trusted:
            return
        from jcc import policy, quick
        self._sweep(moved_on=True, chat=chat)
        if not chat:
            return
        with self.lock:
            before, waiting = self.last.pop(chat, None), self.pending.pop(chat, None)
            self.again.discard(chat)
            if not before or time.time() - before["at"] > REPLY_WITHIN:
                if waiting and not (before or {}).get("counted"):
                    self._learn(waiting)                 # (nothing was said against it: it worked)
                return
            text = _plain(text, MOST_TEXT + 1)
            if before["phrase"] and quick.normalise(text) == before["phrase"] and time.time() - before["at"] < AGAIN_WITHIN:
                self.again.add(chat)                     # (it did not work: neither a lesson nor a habit comes of it)
                self._unlearn(waiting)
                self._later(lambda phrase=before["phrase"]: self.store.write(("delete from habits where phrase=?", (phrase,))))
                return
            wrong = corrects(text, before["asked_back"])
            if not wrong:
                if waiting and not before.get("counted"):       # (counted: marked "not helpful", so it did not work)
                    self._learn(waiting)
                if THANKS.search(text):
                    self._later(lambda ident=before["id"]: self.store.write(("update answers set good=1 where id=?", (ident,))))
                return
            self._unlearn(waiting)
            if not before.get("counted"):                # (pressed "not helpful" already: counted once)
                self._was_wrong(before)
            if len(text) > MOST_TEXT or before["remembered"] or _SECRETIVE.search(text) or policy._SUSPECT_FACT.search(text):
                return
            first = waiting or {**before, "said": ""}    # (corrected twice over: still about what was asked first)
            if first["asked"] and says_something(text):
                self.pending[chat] = {**first, "chat": chat, "said": (first["said"] + "; then: " + text if first["said"] else text)[:MOST_TEXT],
                                      "worked": "", "answered": 0.0}

    def _was_wrong(self, answer: dict) -> None:
        """An answer turned out wrong: it counts against the model, the lessons that went with it and the shortcut that did it."""
        steps = [("update answers set wrong=1, good=0 where id=?", (answer["id"],))]
        for ident in answer["lessons"]:
            lesson = next((row for row in self.lessons if row["id"] == ident), None)
            if not lesson:
                continue
            lesson["missed"] += 1
            if lesson["missed"] >= 2 and lesson["missed"] * 2 > lesson["used"] and not lesson["edited"]:
                self.lessons.remove(lesson)
                self._index = None
                steps.append(("delete from lessons where id=?", (ident,)))
            else:
                steps.append(("update lessons set missed=? where id=?", (lesson["missed"], ident)))
        phrase = answer["phrase"]
        steps.append(("delete from habits where phrase=?", (phrase,)))
        if phrase in self.shortcuts:
            self.shortcuts[phrase]["off"] = 1            # (never made again by itself)
            steps.append(("update shortcuts set off=1 where phrase=?", (phrase,)))
        now = time.time()

        def save():
            self.store.write(*steps)
            self._measure(now)
        self._later(save)

    def _learn(self, waiting: dict) -> None:
        """A correction that worked becomes a lesson. It counts from this moment; it is saved behind it."""
        if not waiting["answered"] or waiting.get("lesson") or not self.on:
            return
        now = time.time()
        same = [row for row in self.lessons if not row["edited"] and row["asked"].lower() == waiting["asked"].lower()]
        row = {"at": now, "chat": waiting["chat"], "kind": waiting["kind"], "asked": waiting["asked"], "said": waiting["said"], "worked": waiting["worked"],
               "id": max([int(now * 1000)] + [r["id"] + 1 for r in self.lessons]), "instant": int(bool(waiting["instant"])), "used": 0, "missed": 0, "last": 0.0, "edited": 0}
        over = sorted((r for r in self.lessons if r not in same and not r["edited"]), key=lambda r: max(r["last"], r["at"]))[:max(0, len(self.lessons) - len(same) + 1 - MOST_LESSONS)]
        gone = same + over                               # (a newer lesson about the same words replaces the older one)
        self.lessons = [r for r in self.lessons if r not in gone] + [row]
        self._index = None
        waiting["lesson"] = row["id"]
        steps = [("delete from lessons where id=?", (r["id"],)) for r in gone]
        steps.append(("insert into lessons (id, at, chat, kind, asked, said, worked, instant) values (?,?,?,?,?,?,?,?)",
                      tuple(row[name] for name in ("id", "at", "chat", "kind", "asked", "said", "worked", "instant"))))
        self._later(lambda: self.store.write(*steps))

    def _unlearn(self, waiting: dict | None) -> None:
        """A correction that already counted (its owner had gone on in another chat) did not work after all."""
        ident = (waiting or {}).pop("lesson", None)
        lesson = next((r for r in self.lessons if r["id"] == ident), None)
        if lesson and not lesson["edited"]:
            self.lessons.remove(lesson)
            self._index = None
            self._later(lambda: self.store.write(("delete from lessons where id=?", (ident,))))

    # ------------------------------------------------------------------ how it was answered
    def answered(self, ident: str, chat: str, text: str, answer: str, brain: str, *, started: float, first: float = 0.0, seconds: float = 0.0, steps=(), calls=(),
                 status: str = "done", spoken: bool = False, exposed: bool = False, trusted: bool = True, lessons=(), instant: bool = False) -> None:
        """An answer is finished. calls: the tools it used, as (name, arguments)."""
        if not self.on:
            return
        if not trusted or status != "done":              # (one that failed says nothing about the model: the network, a limit)
            with self.lock:
                self.last.pop(chat, None)
                self.pending.pop(chat, None)
            return
        from jcc import quick
        asked = _plain(text, MOST_TEXT + 1)
        usable = len(asked) <= MOST_TEXT and not _SECRETIVE.search(asked)
        phrase, kind, now = quick.normalise(asked) if usable else "", kind_of(text), time.time()
        kept = [" ".join(str(value) for value in args.values()) for name, args in calls if name in ("remember", "forget")]
        remembered = bool(kept)
        with self.lock:
            if started <= self.erased:
                return
            self.last[chat] = {"id": ident, "chat": chat, "at": now, "asked": asked if usable else "", "kind": kind, "phrase": phrase, "lessons": list(lessons), "instant": instant,
                               "asked_back": str(answer).rstrip().endswith("?"), "remembered": remembered}
            if remembered:
                self._told_anew(" ".join(kept))
            waiting = self.pending.get(chat)
            if waiting:
                if not remembered and not _FAILED.search(str(answer)[:400]):
                    # (What was done in a chat that has read outside content is not kept: a page could have had a hand in it.)
                    waiting["answered"], waiting["worked"] = now, "" if exposed else _plain("; ".join(str(step) for step in list(steps)[-3:]), 160)
                else:
                    self.pending.pop(chat)               # (remembered as a fact instead, or it did not work)
            if len(self.last) > 60:
                self.last.pop(next(iter(self.last)))
        action = None if instant or exposed or not phrase or chat in self.again or len(calls) != 1 else shortcut_action(phrase, answer, *calls[0])

        def save():
            if started <= self.erased:
                return
            self.store.write(("insert or replace into answers (id, at, chat, kind, brain, spoken, seconds, first, steps, wrong, lessons) values (?,?,?,?,?,?,?,?,?,?,?)",
                              (ident, now, chat, kind, brain, int(spoken), seconds, first, len(steps), 0, json.dumps(list(lessons)))),
                             ("delete from answers where at < ?", (now - KEEP,)), ("delete from habits where at < ?", (now - KEEP,)))
            if action:
                self._habit(phrase, action, now, chat)
            if now - self._ups_at > 3600:
                self._measure(now)
        self._later(save)

    def _told_anew(self, words: str) -> None:
        """The owner asked for something to be remembered: a shortcut about the same thing may be out of date, so it is
        dropped and can be learned again."""
        words = set(re.findall(r"\w{3,}", words.lower())) - {"the", "open", "play", "user", "wants", "when", "put", "always", "and", "for"}
        gone = [phrase for phrase, row in self.shortcuts.items() if not row["off"] and words & set(re.findall(r"\w{3,}", phrase))]
        for phrase in gone:
            self.shortcuts.pop(phrase)
        if gone:
            self._later(lambda: self.store.write(*[("delete from shortcuts where phrase=?", (phrase,)) for phrase in gone]))

    def _habit(self, phrase: str, action: dict, now: float, chat: str) -> None:
        with self.lock:
            if phrase in self.shortcuts or sum(1 for row in self.shortcuts.values() if not row["off"]) >= MOST_SHORTCUTS:
                return
        text = json.dumps(action, sort_keys=True)
        # The same words did something else this time: it depends on something, so counting starts again.
        self.store.write(("delete from habits where phrase=? and action<>?", (phrase, text)),
                         ("insert into habits (phrase, action, at, count, chats) values (?,?,?,1,?) on conflict (phrase, action) do update set count=count+1, at=excluded.at,"
                          " chats=chats || excluded.chats", (phrase, text, now, f"|{chat}|")))
        count = self.store.read("select count, chats from habits where phrase=?", (phrase,))
        if not count or count[0]["count"] < SHORTCUT_AFTER:
            return
        with self.lock:
            if not self.on:
                return
            self.shortcuts[phrase] = {"phrase": phrase, "action": action, "at": now, "used": 0, "last": 0.0, "off": 0, "chats": count[0]["chats"]}
        self.store.write(("insert or ignore into shortcuts (phrase, action, at, chats) values (?,?,?,?)", (phrase, text, now, count[0]["chats"])), ("delete from habits where phrase=?", (phrase,)))

    # ------------------------------------------------------------------ using it
    def _alike(self, text: str) -> list[tuple[float, dict]]:
        """The lessons with how alike each one's request is to this one, best first."""
        from jcc import quick
        from jcc.decide_learn import Index
        with self.lock:
            rows = list(self.lessons)
            if not rows:
                return []
            if self._index is None:
                self._index = Index([{"id": i, "text": quick.normalise(row["asked"]), "row": row} for i, row in enumerate(rows)])
            index = self._index
        found = [(score, hit["row"]) for score, hit in index.top(quick.normalise(str(text)), 12)]
        return sorted(found, key=lambda pair: (-pair[0], -pair[1]["at"]))

    def hint(self, text: str, most: int = 2) -> tuple[str, list[int]]:
        """What an AI is told with this request: the lessons that fit ("" when none does), and which they are."""
        if not self.on or not self.lessons or len(str(text)) > 2000:
            return "", []
        kind = kind_of(text)
        fits = [row for score, row in self._alike(text) if score + (0.2 if row["kind"] == kind != "questions" else 0.0) >= FIT][:most]
        lines = []
        for row in fits:                                 # (the best fit always goes; the next one only if there is room)
            line = "\n- " + told(row)
            if lines and len(_HINT) + sum(map(len, lines)) + len(line) + 1 > MOST_HINT:
                break
            lines.append(line)
        fits = fits[:len(lines)]
        if not fits:
            return "", []
        now = time.time()
        with self.lock:
            for row in fits:
                row["used"], row["last"] = row["used"] + 1, now
        used = [(row["id"], row["used"]) for row in fits]
        self._later(lambda: self.store.write(*[("update lessons set used=?, last=? where id=?", (count, now, ident)) for ident, count in used]))
        return _HINT + "".join(lines) + ")", [row["id"] for row in fits]

    def leave_to_ai(self, text: str) -> bool:
        """The owner has corrected an instant command much like this one: the AI, which is told how they want it, does it."""
        if not self.on or not any(row["instant"] for row in self.lessons):
            return False
        return any(score >= FIT_QUICK and row["instant"] for score, row in self._alike(text)[:3])

    def stronger(self, text: str) -> bool:
        """Whether the quick model has needed correcting too often for this kind of request."""
        return self.on and bool(self._ups) and kind_of(text) in self._ups

    def shortcut(self, text: str) -> dict | None:
        """What these exact words have always led to ({"tool", ...}), or None."""
        if not self.on or not self.shortcuts or len(str(text)) > MOST_TEXT:
            return None
        from jcc import quick
        row = self.shortcuts.get(quick.normalise(str(text)))
        return None if not row or row["off"] else row["action"]

    def shortcut_used(self, text: str) -> None:
        from jcc import quick
        phrase, now = quick.normalise(str(text)), time.time()
        with self.lock:
            row = self.shortcuts.get(phrase)
            if row:
                row["used"], row["last"] = row["used"] + 1, now
        self._later(lambda: self.store.write(("update shortcuts set used=used+1, last=? where phrase=?", (now, phrase))))

    def warm_first(self) -> str:
        """The Claude model worth keeping ready when there is room for one only: the one this owner's requests go to."""
        if not self.on:
            return "haiku"
        with self.lock:
            quick_one, strong = (self._counts.get("claude:" + name, 0) for name in ("haiku", "sonnet"))
        return "sonnet" if strong >= 20 and strong > 1.5 * quick_one else "haiku"

    # ------------------------------------------------------------------ the owner's own say
    def is_last(self, chat: str, ident) -> bool:
        with self.lock:
            return bool(ident) and (self.last.get(chat) or {}).get("id") == ident

    def rate(self, ident: str, rating: str) -> bool:
        """Good or not helpful, pressed on a reply. False: learning is off, or this is not an answer JARVIS kept a record of."""
        if rating not in ("helpful", "needs_work"):
            raise ValueError("Choose good or not helpful.")
        if not self.on:
            return False
        self.settle()
        found = self.store.read("select * from answers where id=?", (str(ident),))
        if not found:
            return False
        with self.lock:
            answer = next((row for row in self.last.values() if row["id"] == ident), None)
            if rating == "helpful":
                waiting = answer and self.pending.get(answer["chat"])
                if waiting and waiting["answered"]:
                    self._learn(self.pending.pop(answer["chat"]))
                self._later(lambda: self.store.write(("update answers set good=1, wrong=0 where id=?", (ident,))))
            elif not found[0]["wrong"]:
                if answer:
                    answer["counted"] = True
                    self._unlearn(self.pending.get(answer["chat"]))
                self._was_wrong(answer or {"id": ident, "phrase": "", "lessons": json.loads(found[0]["lessons"] or "[]")})
        self._later(lambda: self._measure(time.time()))
        return True

    def switch(self, on: bool) -> None:
        with self.lock:
            _switch(self.cfg).parent.mkdir(parents=True, exist_ok=True)
            atomic_write(_switch(self.cfg), json.dumps({"on": bool(on)}))
            self.on = bool(on)
            self.last.clear()
            self.pending.clear()

    def change_lesson(self, ident: int, said: str) -> None:
        said = _plain(said, MOST_TEXT)
        if len(said) < 3:
            raise ValueError("Write what JARVIS should do, or delete the lesson.")
        if _SECRETIVE.search(said):
            raise ValueError("Leave passwords, keys and card numbers out of a lesson.")
        self.settle()                                    # (so that this comes after the lesson itself)
        with self.lock:
            row = next((r for r in self.lessons if r.get("id") == ident), None)
            if not row:
                raise ValueError("That lesson is no longer there.")
            row.update(said=said, worked="", edited=1, missed=0)
            self.store.write(("update lessons set said=?, worked='', edited=1, missed=0 where id=?", (said, ident)))

    def drop_lesson(self, ident: int) -> None:
        with self.lock:
            self.lessons = [r for r in self.lessons if r.get("id") != ident]
            self._index = None
        self.settle()
        self.store.write(("delete from lessons where id=?", (ident,)))

    def drop_shortcut(self, phrase: str) -> None:
        """Taken away by its owner: these words go to the AI, and are not made a shortcut again by themselves."""
        with self.lock:
            if phrase not in self.shortcuts:
                return
            self.shortcuts[phrase]["off"] = 1
        self.settle()
        self.store.write(("update shortcuts set off=1 where phrase=?", (phrase,)))

    def forget_chat(self, chat: str) -> None:
        """A chat its owner deleted takes with it what was learned there."""
        with self.lock:
            self.last.pop(chat, None)
            self.pending.pop(chat, None)
            self.lessons = [r for r in self.lessons if r["chat"] != chat]
            mark = f"|{chat}|"
            self.shortcuts = {phrase: row for phrase, row in self.shortcuts.items() if mark not in row["chats"]}
            self._index = None
        if not self.store.path.is_file() and self._queue.empty():
            return
        self.settle()
        self.store.write(("delete from lessons where chat=?", (chat,)), ("delete from answers where chat=?", (chat,)),
                         ("delete from habits where instr(chats, ?)", (mark,)), ("delete from shortcuts where instr(chats, ?)", (mark,)))

    def forget_all(self) -> None:
        with self.lock:
            self.erased = time.time()
            self.last.clear()
            self.pending.clear()
            self.lessons, self.shortcuts, self._index = [], {}, None
        self.settle()
        self.store.erase()
        self._load()

    def act(self, body: dict) -> dict:
        """What the Learning page asked for; always answered with the page as it is now."""
        did, ident = body.get("action") or "show", body.get("id")
        if did in ("on", "off"):
            self.switch(did == "on")
        elif did in ("change", "drop") and isinstance(ident, int) and not isinstance(ident, bool):
            self.change_lesson(ident, str(body.get("said") or "")) if did == "change" else self.drop_lesson(ident)
        elif did == "drop_shortcut":
            self.drop_shortcut(str(body.get("phrase") or ""))
        elif did == "forget_all":
            self.forget_all()
        elif did != "show":
            raise ValueError("Unknown action.")
        return self.overview()

    def overview(self) -> dict:
        """For the Learning page."""
        self._sweep()
        self.settle()
        now = time.time()
        self._measure(now)

        def span(start: float, end: float) -> dict:
            row = (self.store.read("select count(*) n, sum(wrong) wrong, avg(case when first > 0 then first end) first from answers where at > ? and at <= ?", (start, end)) or [{}])[0]
            return {"answers": row.get("n") or 0, "wrong": row.get("wrong") or 0, "first": round(row["first"], 1) if row.get("first") else None}
        with self.lock:
            return {"on": self.on, "lessons": [{"id": r["id"], "at": r["at"], "asked": r["asked"], "said": r["said"], "worked": r["worked"], "used": r["used"], "edited": bool(r["edited"])}
                                               for r in reversed(self.lessons)],
                    "shortcuts": [{"phrase": r["phrase"], "does": does(r["action"]), "used": r["used"]} for r in sorted(self.shortcuts.values(), key=lambda r: -r["at"]) if not r["off"]],
                    "models": [{"kind": kind, **seen} for kind, seen in sorted(self._ups.items())],
                    "recent": span(now - RECENT, now), "before": span(now - 2 * RECENT, now - RECENT)}


_all: dict[str, Improver] = {}
_all_lock = threading.Lock()


def of(cfg) -> Improver:
    """The one that belongs to this JARVIS's own data folder."""
    with _all_lock:
        key = str(cfg.state_dir)
        if key not in _all:
            _all[key] = Improver(cfg)
        return _all[key]


_HINT = "\n(This user corrected you before. Follow it if it fits; don't mention it or save it with remember:"


def told(lesson: dict) -> str:
    """A lesson in few words, for the AI."""
    asked, said, worked = clip(lesson["asked"], 80), clip(lesson["said"], MOST_TEXT), lesson["worked"]
    if lesson["edited"]:
        return f'"{asked}": {said}'
    return f'"{asked}": they said "{said}".' + (f" Worked: {clip(worked, 60)}." if worked and len(said) <= 120 else "")


def clip(text: str, most: int) -> str:
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


def shortcut_action(phrase: str, answer: str, tool: str, args: dict) -> dict | None:
    """The single, harmless thing that was done, in a form that can be done again without an AI; None when it cannot be."""
    if tool not in _SHORTCUT_TOOLS or not isinstance(args, dict) or not 4 <= len(phrase) <= 80 or _MOMENT.search(phrase):
        return None
    answer = str(answer).strip()
    if len(answer) > 200 or answer.endswith("?") or _FAILED.search(answer):
        return None                                      # (more was wanted than the action, or it did not go well)
    if tool == "open_app":
        name = " ".join(str(args.get("name") or "").split())
        return {"tool": tool, "name": name} if name and len(name) <= 80 else None
    if tool == "play_music":
        words = " ".join(str(args.get("query") or "").split())
        return {"tool": tool, "query": words[:120], "where": " ".join(str(args.get("where") or "").split())[:20]} if words else None
    address = str(args.get("address_or_search") or "").strip()
    if args.get("site") or args.get("new_tab") or len(address) > 300 or not re.fullmatch(r"https://[\w.-]+\.[a-z]{2,}(?:/[^\s?#]*)?", address, re.I):
        return None                                      # (a plain page only: nothing with words or codes in its address)
    return {"tool": tool, "address": address}


def safe_action(value) -> dict | None:
    """What a shortcut does, looked at again whenever it is read: what is in the file may not have been put there by
    shortcut_action (it can come from another computer: jcc/moving.py). None when it is anything else."""
    try:
        value = json.loads(value) if isinstance(value, str) else value
    except ValueError:
        return None
    if not isinstance(value, dict) or any(not isinstance(one, str) for one in value.values()):
        return None
    tool = value.get("tool")
    if tool == "open_app":
        return {"tool": tool, "name": value["name"]} if re.fullmatch(r"[^\"'`$;|&<>\\/:\x00-\x1f]{1,80}", value.get("name", "")) else None
    if tool == "play_music":
        return {"tool": tool, "query": value["query"][:120], "where": value.get("where", "")[:20]} if value.get("query") else None
    if tool == "open_website" and re.fullmatch(r"https://[\w.-]+\.[a-z]{2,}(?:/[^\s?#]*)?", value.get("address", "")[:301], re.I) and len(value["address"]) <= 300:
        return {"tool": tool, "address": value["address"]}
    return None


def does(action: dict) -> str:
    return {"open_app": "Opens " + str(action.get("name", "")), "open_website": "Opens " + re.sub(r"^https://(?:www\.)?|/$", "", str(action.get("address", ""))),
            "play_music": "Plays " + str(action.get("query", "")) + (" on " + str(action["where"]).title() if action.get("where") else "")}[action["tool"]]
