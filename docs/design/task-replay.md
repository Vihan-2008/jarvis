# Replaying a task done before (not built; for a release after 1.3.0)

**The idea.** When the same words have led to the same steps several times, JARVIS does those steps itself,
with no AI, the way `jcc/improve.py` already does for a single action (open an app, open a page, play music).

**Why it was left out of 1.3.0.** The learning feature keeps nothing from a chat that has read outside
content, because a page could have had a hand in what was done there. A chat in live mode has always read
the screen, so learning a chain of steps from it means loosening that rule. That is a decision for the
learning feature and its owner, not something to slip in with live mode. It is also the less common win:
most repeated requests in real use needed a click by position or typed text, which the safe form below
would not replay.

**The narrow form that could be safe.**

- Steps: only `open_app`, `open_website` (a plain address, as today) and `click_control` by exact name.
  No typing, no keys, no clicks by position. At most six steps.
- Learned only from the same words (no words whose meaning depends on the moment) leading to the same
  steps three times, in the same app.
- Replayed only in that same app, with live mode's view at hand: each press needs exactly one control of
  that name in the window at that moment.
- Every step goes through the policy check again (`jcc/policy.py`). A step that needs a question, or
  whose control is missing, stops the replay there.
- When it stops part-way, the request goes to the AI with what was already done, so nothing is done twice.
- Shown in Settings with the other shortcuts, where each can be switched off or removed.

**What it needs.** Changes to `jcc/improve.py` (recognising and storing a chain, the list in Settings), a
replay in `jcc/assistant.py` beside `_learned`, and tests with a stand-in screen (`tests/test_liveview.py`
has one).
