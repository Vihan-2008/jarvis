"""The real AI on this computer, fetched and asked as the app does it. For GitHub's machines (.github/workflows/installers-trial.yml)."""
import json, os, pathlib, platform, sys, tempfile, time

HOME = pathlib.Path(tempfile.mkdtemp(prefix="jarvis-ai-"))
os.environ.update(JCC_STATE_DIR=str(HOME / "s"), JCC_VAULT=str(HOME / "v"), JCC_NO_CREDMAN="1", JCC_NO_SCREEN="1", JCC_NO_LOCAL_CONFIG="1")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from jcc import assistant, config, ownai, ownvoice, providers, standin, voice_tools  # noqa: E402

cfg = config.load()
SCREEN = "\n\n(Now: Thursday 24 December 2026, 10:15 AM. Nothing is open.)"
ASKS = (("[typed] What is the capital of Australia?", None, "canberra"), ("[spoken] set a timer for ten minutes", "set_timer", ""), ("[spoken] skip this song", "media", ""),
        ("[typed] Explain in two sentences why the sky is blue.", None, "scatter"), ("[typed] Open wikipedia.org", "open_website", ""), ("[typed] Give me three names for a small bakery.", None, ""))


class Helper:
    def __init__(self): self.did = []
    def tools(self): return voice_tools.TOOLS
    def call(self, name, args): self.did.append((name, args)); return "Done.", False
    def alive(self): return True
    def close(self): pass


def fetch(name):
    began = time.time()
    providers.fetch_own(cfg, name)
    while ownai.status(cfg)["fetching"]:
        time.sleep(1)
    now = ownai.status(cfg)
    if not now["ready"] or ownai.model(cfg) != name:
        raise SystemExit(f"FAIL {name} did not come: {now['error']}")
    print(f"OK {name} came and was checked in {time.time() - began:.0f} s; on the disk: {[n for n in ownai.MODELS if ownai._weights(cfg).exists() and ownai.model(cfg) == n]}", flush=True)


def ask(name):
    right = 0
    for text, tool, words in ASKS:
        helper, began, first, said, wrong = Helper(), time.time(), 0, "", False
        session = standin.ApiSession(cfg, "own", name, assistant.standin_prompt(cfg, assistant.settings(cfg), {"name": "JARVIS", "instructions": ""}, "own", model=name), "x",
                                     helper=lambda: helper, shelf={"tools": voice_tools.TOOLS})
        for event in session.events(text + SCREEN):
            if ((event.get("event") or {}).get("delta") or {}).get("type") == "text_delta":
                first = first or time.time() - began
            if event.get("type") == "result":
                said, wrong = event["result"], event["is_error"]
        did = [n for n, _ in helper.did]
        good = not wrong and bool(said.strip()) and did == ([tool] if tool else []) and words in said.lower()
        right += good
        print("ok  " if good else "BAD ", text, "|", did, "|", repr(said[:140]), f"| first words {first:.1f} s, all {time.time() - began:.1f} s", flush=True)
    began, count, start = time.time(), 0, 0
    for piece in providers.stream(cfg, "own", name, [{"role": "user", "content": "Write a story of about 200 words about a lighthouse."}], max_tokens=250):
        if piece.get("text"):
            start = start or time.time(); count += 1
    print(f"SPEED {name}: about {count / max(0.01, time.time() - start):.1f} pieces of a word a second, first after {start - began:.1f} s, without the graphics chip: {bool(ownai._run.get('chip_only'))}; {right} of {len(ASKS)} right", flush=True)
    return right


print(platform.platform(), platform.machine(), f"memory {ownvoice._memory() / 1e9:.2f} GB, graphics {ownai._graphics() / 1e9:.1f} GB, offers {ownai.offers()}, suggests {ownai.suggested()!r}", flush=True)
if not ownai.offers():
    raise SystemExit("It is not offered here: " + ownai.why_not())
bad = 0
for name in ownai.offers():
    fetch(name)
    bad += ask(name) < len(ASKS) - 1
print("files:", json.dumps({p.name: p.stat().st_size for p in ownai.folder(cfg).rglob("*.gguf*")}))
ownai.remove(cfg)
print("after removing:", [p.name for p in ownai.folder(cfg).rglob("*.gguf*")] if ownai.folder(cfg).exists() else [], "running:", ownai.running())
raise SystemExit(1 if bad else 0)
