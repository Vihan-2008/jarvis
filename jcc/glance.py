"""What is seen of JARVIS while its own window is out of sight: one small capsule in a corner, and its taskbar button.

The capsule is the small window of jcc/shell.py Panel (its page: jcc/static/nova-capsule.js). It is there while a spoken
conversation is going on, and while JARVIS is working on something, needs an answer, or has just finished; never while the
app window can be seen, since that shows all of it. This file holds the rules for work; assistant.py keeps the watch.

While JARVIS presses and types in other programs the line at the bottom of the screen (jcc/overlay.py) says what it is
doing, so the capsule steps aside: two notes would say the same thing, and it could lie over what is being pressed.
"""
from __future__ import annotations

import time

SETTLE = 1.0          # a request answered quicker than this never brings the capsule up
ACTING = 6.0          # how long after a press in another program JARVIS still counts as working there
RESULT = {"done": 7.0, "failed": 12.0}      # how long an ending stays
CARD = 600.0          # an answer stays on its card this long if nobody puts it away; an email that was not sent, until they do
LIFTED = 2.5          # on a Mac: how long after a press on the capsule the app window may stand in front because of it
PRESENT = 30.0        # the mouse or keyboard was used this recently: its owner is there to see the capsule


class Glance:
    def __init__(self, agent, clock=time.time, idle=None):
        self.agent, self.clock = agent, clock
        if idle is None:
            from jcc import winctl
            idle = winctl.idle_seconds
        self.idle = idle
        self.seen: set[str] = set()          # requests the capsule has shown
        self.put_away: set[str] = set()      # ...and those its owner put it away for
        self.ended: tuple[str, float] | None = None     # (request, until when its ending is shown)
        self.acted_at = 0.0
        self.card = 0.0                      # the card (jcc/cards.py) that was put away or seen in the app itself: when it had come up

        self.pressed_at, self.writing = 0.0, False    # on a Mac: when the capsule was last pressed; its owner writes on the card
        self.under = 0                       # the program that had the keyboard before a box on the card was pressed

    def able(self) -> bool:
        """Only JARVIS's own window program can say whether the app window is in sight."""
        popup = self.agent.popup
        return bool(popup and getattr(popup, "WORKS", False))

    def acting(self) -> bool:
        return self.clock() - self.acted_at < ACTING

    def loose(self) -> bool:
        """Do presses go through the capsule? While JARVIS presses in other programs; never while it waits for an answer."""
        return self.acting() and not self._asked() and self._carded() != "new"

    def _carded(self) -> str:
        """Is there a card to show: "new" (it came up after the last press in another program), "old", or ""."""
        cards = getattr(self.agent, "cards", None)
        card, at = (cards.card, cards.shown_at) if cards else (None, 0.0)
        if not card or at <= self.card or (self.clock() - at > CARD and card.get("state") != "writing"):
            return ""
        return "new" if at >= self.acted_at else "old"

    def _running(self) -> list:
        with self.agent.lock:
            return [t for t in self.agent.turns.values() if not getattr(t, "compact", False) and not t.stopping]

    def _asked(self) -> bool:
        with self.agent.lock:
            return bool(self.agent.pending)

    def state(self) -> str:
        """For the taskbar button: "ask", "busy" or ""."""
        return "ask" if self._asked() else "busy" if self._running() else ""

    def wanted(self) -> bool:
        """Should the capsule be up for work? (Whether the app window is in sight is asked last: that costs the most.)"""
        if not self.able():
            return False
        now = self.clock()
        ended = self.ended and now < self.ended[1]
        running = [t for t in self._running() if now - t.started > SETTLE and t.id not in self.put_away]
        asked, carded = self._asked(), self._carded()
        if not (ended or running or asked or carded):
            return False
        if self.acting() and self.agent.marks_on() and not asked and carded != "new":
            return False
        if self.agent.main_in_sight():
            self.ended = None                # seen in the app itself
            if carded:
                self.card = self.agent.cards.shown_at
            return False
        self.seen.update(t.id for t in running)
        return True

    def finished(self, turn, status: str) -> bool:
        """A request has ended. True when the capsule shows it, so no notification is needed. An owner who is away gets
        the notification instead: that one is still there when they come back."""
        self.put_away.discard(turn.id)
        shown = turn.id in self.seen
        self.seen.discard(turn.id)
        if status not in RESULT or not shown or not self.able() or not self.agent.popup.shown() or self.agent.main_in_sight():
            return False
        idle, now = self.idle(), self.clock()
        # (What JARVIS itself pressed counts as input too, so only a touch after that says someone is there.)
        if idle is None or idle > PRESENT or now - idle < self.acted_at + 1.5:
            return False
        self.ended = (turn.id, now + RESULT[status])
        return True

    def dismiss(self) -> None:
        """Put away by its owner: the work carries on, and only a question brings the capsule back for it."""
        self.put_away.update(t.id for t in self._running())
        self.ended = None
        if getattr(self.agent, "cards", None):
            self.card = self.agent.cards.shown_at

    def pressed(self) -> None:
        """The capsule is pressed, on a Mac. That brings JARVIS to the front, and can lift its covered window for a moment."""
        self.pressed_at = self.clock()

    def _brought(self) -> bool:
        """Has the app window been asked for since that press ("Open in JARVIS")?"""
        shell = getattr(self.agent, "shell", None)
        return bool(shell) and getattr(shell, "brought", 0.0) >= self.pressed_at

    def lifted(self) -> bool:
        """Does the app window stand in front only because the capsule was pressed? Nobody has looked at it then."""
        return (self.writing or self.clock() - self.pressed_at < LIFTED) and not self._brought() and self.agent.popup.shown()

    def typing(self, on: bool) -> None:
        """Its owner pressed a box on the card, or has finished in it. The program that had the keyboard gets it back, unless
        they have gone to another one themselves."""
        from jcc import policy, system, winctl
        front, mac = winctl.foreground(), system.kind() == "mac"
        self.writing = on and mac
        own = bool(front) and bool(policy.OWN_WINDOW.search(winctl.title_of(front) or ""))
        if on:
            self.under = self.under if own else front
        elif mac:
            if self._brought():
                return                       # (its owner opened JARVIS from the capsule: that is where the keyboard belongs)
            # (macOS goes on naming the program under the capsule as the one in front while JARVIS has the keyboard. Raising
            # it needs Accessibility: without that nothing is asked for here, and it takes one press on the program.)
            under = self.under if own or not front else front
            if under and winctl.may_raise() and winctl.exists(under):
                winctl.focus(under)
        elif self.under and (own or not front) and winctl.exists(self.under):
            winctl.focus(self.under)

    def acted(self) -> None:
        """JARVIS is about to press or type in another program."""
        fresh, self.acted_at = not self.acting(), self.clock()
        popup = self.agent.popup
        if not self.able() or not popup.shown():
            return
        if self.agent.voice_showing() or not self.agent.marks_on():
            popup.through(True)              # it stays, and presses go through it
        else:
            popup.hide(now=True)
        if fresh:
            time.sleep(0.12)                 # (the window program is told at once; it is gone before the press lands)
