"""Sending an email through Apple's Mail app: a draft its owner can see, then that very draft sent after their yes.

Mail is asked with its own AppleScript commands. Every word of the message goes to osascript as an argument, never into
the script itself, so nothing in a message can ever be run. The scripts below are the only ones used.

Only the draft made here is ever sent, and only while it still says what its owner said yes to. Whatever cannot be told
for certain is reported as not sent, or as not confirmed; it is never called sent.
"""
from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass

NOT_ALLOWED = ("macOS has not yet allowed JARVIS to use the Mail app. Open System Settings, Privacy & Security, Automation, and switch on Mail under "
               "JARVIS (or under Terminal, if you started it from there). Then try again.")
END = "\x1e"                      # between the parts of what a script answers (a character no email holds)

ACCOUNTS = """on run argv
  set found to ""
  tell application "Mail"
    repeat with one in (every account whose enabled is true)
      repeat with place in (email addresses of one)
        set found to found & (place as text) & linefeed
      end repeat
    end repeat
  end tell
  return found
end run"""

DRAFT = """on run argv
  set theSubject to item 1 of argv
  set theBody to item 2 of argv
  set theSender to item 3 of argv
  tell application "Mail"
    set theDraft to make new outgoing message with properties {subject:theSubject, content:theBody, visible:true}
    if theSender is not "" then set sender of theDraft to theSender
  end tell
  repeat with n from 4 to (count of argv)
    set thePlace to item n of argv
    tell application "Mail" to tell theDraft to make new to recipient at end of to recipients with properties {address:thePlace}
  end repeat
  tell application "Mail"
    activate
    return (id of theDraft) as text
  end tell
end run"""

# What the draft with this number says now: its sender, subject, every address it goes to (copies included), and text.
LOOK = """on run argv
  set theNumber to (item 1 of argv) as integer
  set mark to character id 30
  tell application "Mail"
    set hits to (every outgoing message whose id is theNumber)
    if (count of hits) is not 1 then return "gone"
    set theDraft to item 1 of hits
    set places to ""
    repeat with one in (to recipients of theDraft)
      set places to places & (address of one) & linefeed
    end repeat
    repeat with one in (cc recipients of theDraft)
      set places to places & (address of one) & linefeed
    end repeat
    repeat with one in (bcc recipients of theDraft)
      set places to places & (address of one) & linefeed
    end repeat
    return "here" & mark & (sender of theDraft) & mark & (subject of theDraft) & mark & places & mark & ((content of theDraft) as text)
  end tell
end run"""

SEND = """on run argv
  set theNumber to (item 1 of argv) as integer
  tell application "Mail"
    set hits to (every outgoing message whose id is theNumber)
    if (count of hits) is not 1 then return "gone"
    if (send (item 1 of hits)) then return "taken"
    return "refused"
  end tell
end run"""

# How many messages with this subject still wait in the Outbox.
WAITING = """on run argv
  set theSubject to item 1 of argv
  tell application "Mail" to return (count of (every message of outbox whose subject is theSubject)) as text
end run"""


class Problem(Exception):
    """Mail could not be used. The message says why, in words for the owner."""


def _ask(script: str, *given: str, run=None, wait: float = 60.0) -> str:
    try:
        done = (run or subprocess.run)(["osascript", "-e", script, *[str(one) for one in given]], capture_output=True, text=True, timeout=wait,
                                       stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Problem("The Mail app did not answer.") from None
    except OSError:
        raise Problem("The Mail app could not be asked.") from None
    if done.returncode != 0:
        said = str(done.stderr or "")
        raise Problem(NOT_ALLOWED if "-1743" in said or "not authorized" in said.lower() else "The Mail app did not do it.")
    return (done.stdout or "").rstrip("\n")


def accounts(run=None) -> list[str]:
    """The addresses of the accounts that are switched on in Mail."""
    return list(dict.fromkeys(line.strip().lower() for line in _ask(ACCOUNTS, run=run).splitlines() if "@" in line))


def pick(using: str, mine: list[str]) -> str:
    """Which of Mail's accounts a message goes from: the one named, or the only one there is; "" when that is not clear."""
    said = " ".join(str(using or "").lower().split())
    exact = [one for one in mine if one in said.split() or one == said]
    if "@" in said:
        return exact[0] if len(exact) == 1 else ""
    if len(mine) == 1:
        return mine[0]
    # ("my school one", "asha.k": words that belong to one address only)
    plain = {"mail", "email", "account", "from", "with", "using", "apple", "icloud", "the", "app", "this", "mac"}
    words = [word for word in said.replace(",", " ").split() if len(word) > 2 and (word not in plain or word == "icloud")]
    hits = [one for one in mine if words and all(word in one for word in words)]
    return hits[0] if len(hits) == 1 else ""


@dataclass
class Draft:
    number: str
    sender: str
    to: list[str]
    subject: str
    body: str


def draft(to: list[str], subject: str, body: str, sender: str, run=None) -> Draft:
    """Write the message as a new draft in Mail, in a window its owner can see. Nothing is sent."""
    number = _ask(DRAFT, subject, body, sender, *to, run=run).strip()
    if not number.lstrip("-").isdigit():
        raise Problem("The Mail app did not say which draft it made.")
    return Draft(number, sender, [one.lower() for one in to], subject, body)


def _same_words(text: str) -> str:
    return " ".join(str(text).split())


def changed(one: Draft, run=None) -> str:
    """"" while the draft still says what was agreed; otherwise what is different, in a few words."""
    parts = _ask(LOOK, one.number, run=run).split(END)
    if parts[0] != "here" or len(parts) != 5:
        return "the draft is not open any more"
    _, sender, subject, places, content = parts
    if one.sender.lower() not in sender.lower():
        return "it would go from another account"
    if sorted(line.strip().lower() for line in places.splitlines() if line.strip()) != sorted(one.to):
        return "who it goes to was changed"
    if _same_words(subject) != _same_words(one.subject):
        return "its subject was changed"
    if _same_words(one.body) not in _same_words(content):          # (Mail may add a signature under it)
        return "its text was changed"
    return ""


def send(one: Draft, run=None, pause=time.sleep, patience: float = 24.0) -> tuple[str, str]:
    """Send that draft, if it is still what was agreed: ("sent", ""), ("not sent", why) or ("not confirmed", why)."""
    try:
        different = changed(one, run)
    except Problem as problem:
        return "not sent", str(problem)
    if different:
        return "not sent", different[0].upper() + different[1:] + "."
    try:
        said = _ask(SEND, one.number, run=run, wait=90.0).strip()
    except Problem as problem:                                    # (it was asked to send: whether it did is not known)
        return "not confirmed", str(problem)
    if said == "gone":
        return "not sent", "The draft is not open any more."
    if said != "taken":
        return "not confirmed", "Mail did not say that it took the message."
    waited, clear = 0.0, 0
    while waited < patience:
        pause(2.0)
        waited += 2.0
        try:
            left = _ask(WAITING, one.subject, run=run).strip()
        except Problem as problem:
            return "not confirmed", str(problem)
        clear = clear + 1 if left == "0" else 0
        if clear >= 2:                                            # (twice in a row: a message can take a moment to reach the Outbox)
            return "sent", ""
    return "not confirmed", "It is still in Mail's Outbox."
