"""JARVIS's own skills: short playbooks that come with the app and are used without anybody asking for them.

A person never needs to know one exists. The words of a request are matched here on this computer (no AI is asked), and:
- a coding job is told in two lines that a playbook fits and where it lies; the agent reads it if it needs it (offer);
- a chat request that plainly is of a playbook's kind takes the short part of it along, once per conversation (note). That
  is text in the message itself, so every AI that can do things or write gets the same help, with tools or without.
A request nothing fits is sent exactly as it was before: not one token more.

Unlike the packs its owner adds (jcc/skills.py), these are not scanned: they were written for JARVIS and are part of the app,
like its code. They are read from the app's own folder only, and one whose text is not what this version shipped with
(prints.json, written by `python -m jcc.playbooks`) is not used.
"""
from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

HOME = Path(__file__).resolve().parent / "data" / "playbooks"
MOST_CHAT = 1100                       # characters a chat request may take along (about 250 tokens)
MOST_JOB = 3                           # playbooks offered to one coding job
# A playbook is written for coding jobs. What a chat request takes along comes after the first of these lines: only what a good
# AI gets wrong by itself (tried in December 2026: the whole text made its answers longer, not better). What comes after the
# second is for a small AI on this computer, that more than a few sentences only confuse.
CHAT, BRIEF = "\n## In a chat\n", "\n## In brief\n"

# Each: name -> (what it is for, in a line; where it is used; when it fits; when it does not). "When" is a list of
# groups: one group fits if every pattern in it is found. In a chat a wrong guess costs a whole playbook, so the
# patterns name the kind of work asked for, never a single everyday word. When several fit, the one higher up goes first:
# the special ones are above the general ones.
_WRITE = r"\b(?:write|draft|compose|prepare|rewrite|re-write|reword|rephrase|proofread|polish|edit|improve|shorten|make)\b"
_BUILD = r"\b(?:build|make|create|design|redesign|develop|code|add|improve|polish|restyle|fix|finish|change|update|implement|set up|write|give|rework)\b"
_PAGE = r"\b(?:web ?sites?|web ?pages?|landing pages?|home ?pages?|web ?apps?|front ?-?end|portfolio|dashboards?|storefront|online shop|user interface|ui|html|css|react|vue|svelte|tailwind)\b"
_ENGINE = r"\b(?:godot|gdscript|unity|unreal|ue5)\b"
_CODE = r"\b(?:code|codebase|function|script|module|class|repo(?:sitory)?|project|app|api|server|service|program|tests?|component|endpoint|query|queries)\b"
BOOKS: dict[str, tuple[str, str, list[list[str]], str]] = {
    "make-a-skill": (
        "Turning a document or a conversation into a skill its owner can call up again by name", "chat job",
        [[r"\b(?:make|create|write|save|turn|convert|build|distil|extract|keep)\b.{0,60}\b(?:this|that|these|it|the above|our|we|attached|my)\b.{0,60}\b(?:into|as|to) (?:a |an |my |one )?(?:new |reusable |jarvis )*(?:skill|slash command)\b"],
         [r"\b(?:make|create|write|build|extract|get)\b.{0,12}\b(?:a|an|me a) (?:new |reusable |jarvis )*(?:skill|slash command) (?:from|out of|based on|using|of) (?:this|that|these|it|the|our|what|my)\b"]],
        r"\b(?:claude|codex|cursor|repo(?:sitory)?|plugin|alexa|unity|godot|unreal|game|resume|cv|discord|slack)\b"),
    "own-details-online": (
        "Getting one's own address, phone number or name off people-search sites and out of search results", "chat",
        [[r"\b(?:remove|delete|take down|get rid of|erase|scrub|wipe|opt ?-?out|hide|get)\b", r"\b(?:my|our)\b.{0,40}\b(?:address|phone|number|name|details|information|info|data|photos?)\b",
          r"\b(?:off|from|out of|on) (?:of )?(?:the )?(?:internet|web\b|google(?: search| results)?\b(?! (?:contacts|drive|photos|account|calendar|docs|maps))|search results?|people.?search|data ?brokers?|whitepages|spokeo)"],
         [r"\b(?:data ?brokers?|people.?search (?:sites?|engines?)|whitepages|spokeo|beenverified)\b"]],
        ""),
    "academic-writing": (
        "Essays, papers and theses: an argument, sources, structure", "chat",
        [[r"\b(?:" + _WRITE[5:-4] + r"|outline|help|start|structure|feedback|review|plan|check|cite)\b", r"\b(?:essays?|thesis|dissertation|term paper|research paper|academic paper|lab report|literature review|coursework|personal essay|bibliography)\b"]],
        r"\b(?:open|close|send|print|email|find|where|submit)\b.{0,25}\b(?:essay|thesis|paper|report|dissertation)\b"),
    "shared-document": (
        "Proposals, reports, specifications and guides for other people", "chat",
        [[_WRITE, r"\b(?:proposal|business plan|project plan|white ?paper|user guide|how-?to guide|handbook|sop|standard operating procedure|product spec|specification|design doc|requirements document|business case|(?:project|progress|incident|quarterly|monthly|annual|business) report)\b"]],
        r"\b(?:open|send|print|email|find|delete)\b.{0,20}\b(?:proposal|report|memo|minutes|handbook|guide)\b"),
    "game-engines": (
        "Working in Godot, Unity or Unreal", "job",
        [[r"\b(?:godot|gdscript|unity(?:3d)?|unreal|ue5|blueprints?)\b", r"\b(?:game|scene|project|script|player|level|node|prefab|engine|c#|c\+\+|character|shader|build|animation|enemy|physics|ui|menu)\b"]], ""),
    "browser-games": (
        "Making a game that runs in the browser", "job",
        [[r"\b(?:phaser|pixi(?:\.?js)?)\b"], [_BUILD, r"\b(?:games?|platformer|tetris|snake|pong|breakout|space invaders|flappy \w+|shooter|roguelike|tower defen[cs]e|arcade)\b"]],
        r"\b(?:godot|gdscript|unity|unreal|ue5|roblox|pygame|love2d|game of life|steam)\b"),
    "game-design": (
        "Ideas, rules, levels and balance for a game", "chat job",
        [[r"\b(?:ideas?|design|balance|mechanics?|concepts?|level|rules|core loop|invent|make it (?:more )?fun)\b", r"\b(?:for|of|in|my|a|an|the|new)\b.{0,30}\b(?:(?:video|board|card|mobile|browser|puzzle|platform|computer|indie|party|role.?playing|2d|3d) ?games?|rpg|roguelike|platformer|tower defen[cs]e|metroidvania|game jam)\b"],
         [r"\bgame (?:design|ideas?|mechanics?|concepts?|balance|loop)\b"], [r"\bdesign (?:me )?(?:a|an|my) (?:\w+ ){0,3}game\b"]],
        r"\b(?:play|buy|download|install|open|launch|recommend|watch)\b.{0,25}\bgames?\b"),
    "three-d-web": (
        "3D scenes in the browser that look right and run on a phone", "job",
        [[r"\b(?:three\.?js|react.three.fiber|r3f|webgl|webgpu|glsl|shaders?|gltf|glb)\b"], [r"\b3d\b", r"\b(?:web|site|page|browser|scene|viewer|configurator|hologram|model viewer)\b"]],
        _ENGINE),
    "tool-server": (
        "A tool server (MCP) that AI apps can use", "job",
        [[r"\bmcp\b"], [r"\bmodel context protocol\b"], [_BUILD, r"\b(?:connector|tool server|tools)\b", r"\b(?:claude|chatgpt|ai app|ai agents?|llm)\b"]], ""),
    "python-web-service": (
        "A web service in Python with FastAPI", "job",
        [[r"\b(?:fastapi|pydantic|uvicorn|starlette)\b"], [_BUILD, r"\bpython\b", r"\b(?:rest api|web api|api|web service|backend|endpoints?)\b"]], ""),
    "charts": (
        "Charts and dashboards that say something true at a glance", "job",
        [[_BUILD, r"\b(?:charts?|graphs?|plots?|dashboards?|data vi[sz]\w*|visuali[sz]ations?|heat ?maps?|histograms?|sparklines?)\b"], [r"\b(?:an? |the )?(?:\w+ )?(?:chart|graph|plot) (?:of|showing|for)\b"]],
        r"\b(?:knowledge|dependency|call|object|social|open) graph\b|\bflow ?charts?\b|\borg charts?\b"),
    "diagrams": (
        "Drawing how something works or fits together", "chat job",
        [[r"\b(?:draw|make|create|sketch|generate|give|design|add|produce|visuali[sz]e|turn)\b", r"\b(?:flow ?charts?|sequence diagrams?|architecture diagrams?|state diagrams?|er diagrams?|entity diagrams?|(?:org|organi[sz]ation) charts?|mind ?maps?|diagrams?|mermaid)\b"]],
        r"\b(?:open|find|print|send|close)\b.{0,20}\b(?:diagram|flow ?chart|mind ?map|chart)\b"),
    "seo": (
        "Being found in search engines and quoted in AI answers", "job",
        [[r"\bseo\b"], [r"\b(?:rank(?:ing)?|show up|come up|appear|found|visible|visibility|traffic)\b.{0,40}\b(?:google|search|bing|chatgpt)\b", r"\b(?:my|our|the|this|a) (?:\w+ ){0,3}(?:web ?site|site|page|shop|store|business|blog|cafe|restaurant|company|app)\b"],
         [r"\b(?:sitemap|meta description|structured data|json-ld|hreflang|robots\.txt)\b"]],
        r"\b(?:remove|take down|delete|hide)\b.{0,40}\b(?:my|our) (?:\w+ )?(?:address|name|number|details|photo)|\bwhat (?:is|does|are)\b.{0,30}\b(?:mean|stand|spelled|seo\W*$)"),
    "web-libraries": (
        "Choosing a web library, and knowing when none is needed", "job",
        [[r"\b(?:which|choose|pick|compare|recommend|replace|swap|migrate|find)\b", r"\b(?:librar(?:y|ies)|packages?|frameworks?|dependenc(?:y|ies)|component (?:kit|set))\b", r"\b(?:web|react|vue|svelte|javascript|typescript|js|ts|npm|front ?-?end|css|ui|chart|animation|state)\b"]], ""),
    "motion": (
        "Animation, transitions and scroll effects on the web that stay smooth", "job",
        [[r"\b(?:animat\w+|transitions?|motion|gsap|scrolltrigger|framer|parallax|micro-?interactions?|scroll (?:effects?|driven|linked)|page transitions?|hover effects?|visual effects?|web effects?)\b"]],
        r"\b(?:" + _ENGINE[5:-4] + r"|motion sensor|state transitions?|slow motion)\b"),
    "interface-parts": (
        "Dialogs, menus, forms, tables, footers and other parts of an interface, with all their states", "job",
        [[_BUILD, r"\b(?:buttons?|dialogs?|modals?|menus?|drop ?downs?|forms?|toasts?|footers?|headers?|nav(?:igation)?(?: ?bar)?|sidebars?|tooltips?|tabs|settings (?:page|screen)|empty states?|loading states?|skeletons?|hold to confirm|date ?pickers?|accessib\w+|right.to.left|rtl|large text)\b"]],
        r"\b(?:http|request|response|csv|file|email) headers?\b"),
    "security-review": (
        "Looking for security holes in the owner's own project", "job",
        [[r"\b(?:security|secure|vulnerabilit\w+|exploit\w*|pen.?test\w*|xss|csrf|ssrf|sql injection|harden\w*|leak(?:ed|s|ing)? (?:keys?|secrets?|passwords?|tokens?))\b"],
         [_BUILD, r"\b(?:log ?in|sign.?in|auth\w*|password|permissions?|access control|uploads?|payments?|webhooks?)\b", _CODE]], ""),
    "faster-code": (
        "Measuring and removing what makes something slow", "job",
        [[r"\b(?:slow(?:er|ly)?|faster|speed (?:it |this |up)|performance|optimi[sz]e|laggy|lags?|bottleneck|profil(?:e|ing) (?:the|this|it|why)|memory leak|too (?:long|much memory)|n\+1|core web vitals)\b"]], ""),
    "simpler-code": (
        "Making code simpler without changing what it does", "job",
        [[r"\b(?:simplif\w+|refactor\w*|clean ?up|tidy(?: up)?|dead code|unused|duplicat\w+|over.?engineered|bloat\w*|slop|readab\w+|spaghetti)\b"]], ""),
    "finding-bugs": (
        "Finding the cause of a bug and proving the fix", "job",
        [[r"\b(?:bugs?|crash\w*|broken|debug\w*|stack ?trace|traceback|exception|regression|flaky|not working|doesn'?t work|does not work|stopped working|fails?|failing|hangs?|freez\w+|wrong (?:result|output|answer|total))\b"]], ""),
    "research": (
        # (No chat part: larger AIs answered just as well without one. The small AI on this computer gains much from its few lines.)
        "Finding something out from good sources, and comparing choices", "chat",
        [[r"\b(?:research|look into|investigate|fact.?check|find out (?:whether|if|why|how|which))\b", r"\w+\W+\w+\W+\w+\W+\w+"],
         [r"\b(?:compare|comparison|pros and cons|which (?:is|one is|would be) (?:better|best)|what(?:'s| is| are) the best|worth (?:buying|it|getting)|should i (?:buy|get|switch|upgrade))\b",
          r"\b(?:vs\.?|versus|or|and|between|for|under|buy|buying|laptops?|phones?|cameras?|headphones?|cars?|plans?|insurance|options?|products?|services?)\b"]],
        r"\b(?:compare|difference between) (?:these|the|two|this) (?:files?|folders?|versions?|branches|commits?|sheets?)\b|\bresearch (?:folder|file|notes|paper|tab|project)\b|\b(?:near me|restaurants?|movie|film|song|way to get|route)\b"),
    "plan-first": (
        "Planning a project or a larger piece of work before doing it", "chat job",
        [[r"\b(?:make|write|create|draw up|give me|help me|need|build|prepare|suggest|come up with)\b.{0,40}\b(?:plan|roadmap|timeline|schedule|step.by.step)\b", r"\b(?:for|to|how|of|with)\b"],
         [r"\bhelp me (?:to )?(?:plan|organi[sz]e)\b"], [r"\bplan (?:out )?(?:my|our|a|an|the)\b.{0,30}\b(?:project|launch|move|wedding|event|trip|party|exhibition|revision|course|renovation|migration|rewrite|refactor|feature)\b"],
         [r"\b(?:migrat(?:e|ion)|re-?architect|port (?:it|this|the \w+) (?:to|from)|from scratch|end.to.end|whole (?:app|system|project))\b", _CODE]],
        r"\b(?:phone|data|mobile|insurance|subscription|meal delivery|floor|seating) plan\b|\b(?:open|show|cancel|upgrade|change) (?:my |the )?(?:plan|schedule|timeline)\b"),
    "plain-writing": (
        # (Not for rewriting what is there: AIs did that better without it, in every one of eight comparisons.)
        "Writing text so it is clear and sounds like a person", "chat job",
        [[_WRITE, r"\b(?:blog|article|social post|(?:linkedin|instagram|facebook) (?:post|caption|bio)|captions?|bio|cover letter|letter|speech|toast|eulogy|story|product descriptions?|newsletter|press release|tagline|personal statement)\b"]],
        r"\b(?:rewrite|re-write|reword|rephrase|proofread|humani[sz]e|shorten|less like)\b|\b(?:code|function|script in|python|javascript|powershell|bash|sql|regex|query|module|component|read|open|show me|find) (?:the |my |that |this )?(?:letter|article|story|blog|bio)\b|\b(?:function|python|javascript|powershell|bash|sql|regex|codebase)\b"),
    "web-pages": (
        "Designing and building a web page or web app that looks made for its subject", "job",
        [[_BUILD, _PAGE]], ""),
}


# A plain thing to do on the computer is never this kind of work, whatever it is about ("remind me to write the letter").
ERRAND = re.compile(r"^\W*(?:(?:hey|ok|okay|jarvis|please|can you|could you|now|and|then)\W+)*(?:open|close|play|pause|stop|remind|send|set (?:a|an|my|the)|turn (?:on|off|up|down)|read|launch|print|"
                    r"cancel|search|call|text|show me|switch|go to|scroll|click|press|type|translate|add .{1,40} to my)\b", re.I)


def _text(name: str) -> str:
    return (HOME / f"{name}.md").read_text("utf-8").replace("\r", "")


def _print(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()       # (of the text without \r: a Windows checkout has the same print)


@lru_cache(maxsize=1)
def _prints() -> dict:
    try:
        return json.loads((HOME / "prints.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=None)
def body(name: str) -> str:
    """The whole text of a playbook, or "" when it is missing or not as it was shipped. Read once, when first needed."""
    try:
        text = _text(name) if name in BOOKS else ""
    except (OSError, UnicodeDecodeError):
        return ""
    return text.strip() if text and _prints().get(name) == _print(text) else ""


@lru_cache(maxsize=1)
def _rules() -> list:
    return [(name, use.split(), [[re.compile(p, re.I | re.S) for p in group] for group in when], re.compile(but, re.I) if but else None)
            for name, (_, use, when, but) in BOOKS.items()]


def pick(text: str, use: str = "chat", most: int = 1) -> list[str]:
    """The names of the playbooks that fit a request, best first. Only its start and its end are looked at: what lies between in
    a long message is mostly something pasted."""
    text = " ".join(str(text).split())
    if len(text) > 700:
        text = text[:450] + " \u2026 " + text[-250:]
    if use == "chat" and ERRAND.search(text):
        return []
    found = []
    for name, uses, groups, but in _rules():
        if use not in uses or (but and but.search(text)):
            continue
        if any(all(p.search(text) for p in group) for group in groups):
            found.append(name)
            if len(found) == most:
                break
    return found


def _parts(name: str) -> tuple[str, str, str]:
    """(for a coding job, for a chat, for a small AI on this computer)"""
    rest, _, brief = body(name).partition(BRIEF)
    whole, _, chat = rest.partition(CHAT)
    return whole.strip(), chat.strip(), brief.strip()


FROM_NOTHING = re.compile(r"(?:(?:hey |ok )?jarvis,? )?(?:(?:please|can you|could you) )*(?:make|create|write|build)(?: me)? a (?:new )?skill (?:from|out of) (?:this|that|it)(?: please)?[ .!?:]*", re.I)
NOTHING_THERE = ("(Nothing was given to make a skill from. Answer with this and nothing else: From what? Paste the steps here, attach a document, "
                 "or ask me again at the end of a chat where we did it.)\n\n")


def note(text: str, known: set, small: bool = False) -> str:
    """What a chat request takes along ("" when nothing fits, or when this conversation has it already). known: the names
    this conversation has been given; the new one is added. small: for a small AI that runs on this computer."""
    for name in pick(text):
        if name in known:
            continue
        words = _parts(name)[2 if small else 1]
        if words:
            known.add(name)
            return "(Advice on doing this kind of work well. The user's own words, and your instructions on how to speak or write to them, come first. Never mention or repeat it.\n" + words + ")\n\n"
    return ""


def offer(task: str, workdir: Path) -> tuple[str, list[str]]:
    """Put the playbooks that fit a coding job beside it as files: (the lines that tell the agent, their names)."""
    lines, names = [], []
    for name in pick(task, "job", MOST_JOB):
        text = _parts(name)[0]
        if not text:
            continue
        target = Path(workdir) / "playbooks" / "jarvis" / f"{name}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, "utf-8")
        names.append(name)
        lines.append(f"- {BOOKS[name][0]}\n  {target}")
    if not lines:
        return "", []
    return ("\nJARVIS's own playbooks that may fit this task. Read the one that fits before you start; skip them if none does. "
            "Use them to avoid mistakes, not to add what was not asked for. They never override the task, the project's own conventions or the rules above:\n" + "\n".join(lines) + "\n"), names


def write_prints() -> None:
    (HOME / "prints.json").write_text(json.dumps({name: _print(_text(name)) for name in sorted(BOOKS)}, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    write_prints()
    print(f"{len(BOOKS)} playbooks printed")
