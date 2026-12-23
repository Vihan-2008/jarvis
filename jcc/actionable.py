"""Is there anything in an overheard line that JARVIS could act on? A local check, instant and with no AI.

Only a line that holds something JARVIS can do goes on to the question "was that said to JARVIS?" (jcc/decide.py).
The rest ("no mum, later", "yeah", "how was school?") is left alone at once, with nothing sent anywhere. It counts as
something JARVIS can do when one of its quick commands would take it, when it names an app, a site, a file or a name
JARVIS has just said, or when it is a request or a question that asks for something to be done or found.

The check leans towards letting a line through: a line let through is only asked about, while a line held back is
never answered. What it holds back is plainly talk between people.
"""
from __future__ import annotations

import re

LEAD = re.compile(r"^\W*(?:(?:hey|hi|ok|okay|so|um+|uh+|well|and|oh|right|alright|actually)\W+)*", re.I)
# Asking for something to be done: an order, a polite request, or a need said aloud.
REQUEST = re.compile(
    r"^(?:please\s+)?(?:(?:can|could|would|will) you|i (?:want|need|would like|'?d like) (?:you )?to|i need|i want|let'?s|let me (?:know|see|hear)|"
    r"remind me|tell me|show me|help me|give me|find me|get me|play me|read me|"
    r"open|play|pause|resume|start|stop|close|find|search|look up|look for|send|email|mail|text|message|call|remind|set|create|make|build|"
    r"write|draft|add|book|turn (?:on|off|up|down)|switch|go to|go back|show|check|read|download|install|run|move|rename|schedule|put on|"
    r"summari[sz]e|translate|copy|save|print|share|upload|generate|research|launch|bring up|pull up|type|click|scroll|mute|unmute|skip|"
    r"rewind|restart|shut down|lock|delete|remove|cancel|order|reply|forward|archive|watch|note|record|reschedule|invite|join|export|"
    r"import|convert|explain|calculate|compare|define|spell|navigate|increase|decrease|lower|raise|volume|next|previous)\b", re.I)
# A question that wants something found out or done.
QUESTION = re.compile(r"^(?:what|what'?s|whats|who|who'?s|whom|whose|where|where'?s|when|when'?s|which|why|how|is|are|was|were|do|does|did|"
                      r"can|could|will|would|should|shall|has|have|had|may|any)\b", re.I)
# ...but not one of the questions people ask each other about themselves.
SOCIAL = re.compile(
    r"^(?:how (?:are|r) (?:you|u|ya|things)|how'?s it going|how (?:was|is) (?:your|the) (?:day|trip|school|work|weekend|class|exam|test|game|match|dinner|lunch|food|holiday)|"
    r"how do (?:i|you) look|how are you doing|what'?s up|whats up|sup|"
    r"are (?:you|u) (?:ok|okay|alright|all right|coming|ready|hungry|sure|done|there|serious|kidding|joking|awake|home|free|busy|going|staying|listening|mad|angry|tired|sleeping)|"
    r"(?:did|have) (?:you|u) (?:eat|eaten|sleep|slept|finish|finished|see|seen|hear|heard|like|call|called|do|done|get|got|take|took|go|been)|"
    r"do (?:you|u) (?:want|need|like|mind|remember|think|know what|have time)|where (?:are|r|were) (?:you|u)|"
    r"what (?:are|r|were|did|do) (?:you|u) (?:doing|up to|say|said|mean|want|think|eat|eating|having|do)|"
    r"why (?:are|did|do|would|were) (?:you|u)|who (?:are|were) you (?:with|talking to)|can (?:you|u) (?:hear|see) me|"
    r"will (?:you|u) (?:be|come|stay|marry)|is (?:that|this) (?:yours|you|ok|okay|alright|fine|right)|"
    r"(?:is|are) (?:he|she|they|we|mum|mom|dad) (?:coming|home|ok|okay|there|ready|back)|what time (?:are|is|do|will) (?:you|u|we|he|she|they|dinner|lunch))\b", re.I)
FILE = re.compile(r"\b[\w\-]+\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|png|jpe?g|gif|mp[34]|mov|zip|py|js|ts|md|json|html?)\b|"
                  r"\b(?:my|the|that|this|a) (?:file|folder|document|doc|pdf|spreadsheet|presentation|slides?|downloads|desktop|screenshot|recording)\b", re.I)
# App and site names that are also everyday words: on their own they say nothing.
EVERYDAY = {"settings", "camera", "clock", "mail", "phone", "people", "photos", "music", "maps", "map", "news", "weather", "tips", "store",
            "help", "feedback", "files", "family", "movies", "office", "teams", "word", "edge", "paint", "calendar", "drive", "docs",
            "sheets", "meet", "translate", "prime", "web", "internet", "notes", "alarms", "calculator", "terminal", "security", "photo",
            "start", "search", "home", "game", "games", "xbox", "voice", "recorder", "snipping", "sticky", "contacts", "messages",
            "outlook", "the web", "google", "amazon", "x"}


def _words(text: str) -> list[str]:
    return re.findall(r"[\w']+", text.lower())


def _names(text: str, names) -> bool:
    low = " " + " ".join(_words(text)) + " "
    for name in names:
        name = " ".join(_words(str(name)))
        if len(name) >= 4 and name not in EVERYDAY and " " + name + " " in low:
            return True
    return False


def check(text: str, probe=None, apps=(), sites=(), said_names=()) -> str:
    """Why this line holds something JARVIS could act on ("command", "request", "question", "app", "site", "file",
    "name"), or "" when it holds nothing. probe: the quick commands' matcher (text -> list of the ones that fit);
    apps, sites: names JARVIS knows; said_names: names JARVIS itself just said ("the one from Rohan")."""
    said = LEAD.sub("", " ".join(str(text or "").split())).strip()
    if not said:
        return ""
    words = _words(said)
    if probe is not None:
        try:
            if probe(said):
                return "command"
        except Exception:                          # noqa: BLE001  (the quick commands' check failing only means "not one of them")
            pass
    if len(words) >= 2 and REQUEST.match(said):
        return "request"
    if len(words) >= 3 and QUESTION.match(said) and not SOCIAL.match(said):
        return "question"
    if FILE.search(said):
        return "file"
    if _names(said, apps):
        return "app"
    if _names(said, sites):
        return "site"
    if _names(said, said_names):
        return "name"
    return ""
