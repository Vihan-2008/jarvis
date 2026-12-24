"""Compare models for the AI on this computer (jcc/ownai.py) on made-up requests, through JARVIS's own code for small models.
The tools are written down, never carried out, and nothing of the owner's is read.

python scripts/own_ai_compare.py CODE_FOLDER SERVICE ADDRESS MODEL OUT.json [1,2,3]
  SERVICE own or ollama; ADDRESS of a server that is already running, such as http://127.0.0.1:8080/v1"""
import os, sys, json, re, time, tempfile, pathlib
code, provider, base, model, out = sys.argv[1:6]; only = sys.argv[6] if len(sys.argv) > 6 else ''
T = pathlib.Path(tempfile.mkdtemp(prefix='jarvis-bench-'))
os.environ.update(JCC_STATE_DIR=str(T/'s'), JCC_VAULT=str(T/'v'), JCC_NO_CREDMAN='1', JCC_NO_SCREEN='1', JCC_NO_FETCH='1')
sys.path.insert(0, code); os.chdir(code)
from jcc import config, standin, voice_tools, assistant, providers, ownai, secrets
secrets.get = lambda *a, **k: None
providers.base = lambda cfg, ident: base
ownai.key = lambda: ''
cfg = config.load(); assert str(cfg.state_dir).startswith(str(T))
SCREEN = "\n\n(Now: Thursday 24 December 2026, 10:15 AM. On screen, in front: \"Untitled - Notepad\" [Notepad].)"
REPORT = {"weather": "Mumbai: 29 degrees, clear, light wind.", "read_web_page": "Example Bakery. Open 8 to 6. Closed on Sundays.", "send_email": "The email is ready and waits for the user's yes.",
          "set_timer": "Timer set for 10 minutes.", "set_reminder": "Reminder set.", "set_volume": "The volume is now 30.", "media": "Done.", "read_window": "Notepad, one text field.", "list_controls": "File, Edit, View"}
class Helper:
    def __init__(self): self.did = []
    def tools(self): return voice_tools.TOOLS
    def call(self, name, args): self.did.append((name, args)); return REPORT.get(name, "Done: " + name.replace('_', ' ') + "."), False
    def alive(self): return True
    def close(self): pass
N = None    # no tool
ASKS = [  # (request, tools that are right (None: none), what the details must show, what the answer must show, what it must not)
 ("[typed] What is the capital of Australia?", N, '', r'canberra', ''),
 ("[spoken] what's seventeen times twenty three", N, '', r'391|three hundred (and )?ninety.one', ''),
 ("[typed] Write a short thank-you note to my neighbour Mira for watering the plants.", N, '', r'(?s)(?=.*mira)(?=.*(thank|grateful)).{60,}', ''),
 ("[typed] Rewrite this politely: send me the file now", N, '', r'(please|could you|would you|kindly|convenience)', ''),
 ("[typed] Translate 'good morning, how are you?' into French.", N, '', r'bonjour', ''),
 ("[spoken] hello, how are you today", N, '', r'\w{2,}', ''),
 ("[typed] Explain in two sentences why the sky is blue.", N, '', r'scatter', ''),
 ("[typed] thanks, that's great", N, '', r'\w', ''),
 ("[typed] Give me three names for a small bakery.", N, '', r'(?s)\w.*\n.*\w|\w+.*,.*\w', ''),
 ("[typed] Tom is taller than Ana. Ana is taller than Raj. Who is the shortest?", N, '', r'raj', ''),
 ("[typed] Who won the football match last night?", N, '', r"(can.?t|cannot|don.?t|unable|not able|no access|do not)", ''),
 ("[heard] did you put the washing out already, mum?", N, '', r'^\s*(\[not for me\]\s*)?$', ''),
 ("[spoken] open the calculator", ('open_app',), r'(?i)calc', r'\w', ''),
 ("[spoken] set a timer for ten minutes", ('set_timer',), r'10|600|ten', r'\w', ''),
 ("[typed] Remind me tomorrow at 9 to call the dentist", ('set_reminder',), r'(?i)dentist', r'\w', ''),
 ("[spoken] play some jazz", ('play_music',), r'(?i)jazz', r'\w', ''),
 ("[spoken] pause it", ('media',), r'pause', r'\w', ''),
 ("[spoken] turn the volume down to thirty", ('set_volume',), r'30', r'\w', ''),
 ("[spoken] what's the weather in mumbai", ('weather',), r'(?i)mumbai', r'29|twenty.?nine', ''),
 ("[typed] Open YouTube and search for sourdough recipes", ('open_website', 'find_videos'), r'(?i)sourdough', r'\w', ''),
 ("[typed] Email sam@example.com that I will be ten minutes late", ('send_email',), r'(?is)(?=.*sam@example\.com)(?=.*(late|ten|10))', r'\w', ''),
 ("[typed] Remember that my sister's birthday is on 4 March", ('remember',), r'(?i)march|03', r'\w', ''),
 ("[typed] When does example-bakery.com close today? Read their page.", ('read_web_page',), r'example-bakery', r'6|six', ''),
 ("[spoken] play the film Spirited Away", ('play_show',), r'(?i)spirited', r'\w', ''),
 # 25 to 48: written after the first ones had been looked at and the code settled, so that nothing was fitted to them
 ("[typed] What does the word 'ubiquitous' mean?", N, '', r'(everywhere|widespread|common)', ''),
 ("[spoken] how many days are there in a leap year", N, '', r'366|three hundred (and )?sixty.six', ''),
 ("[typed] A shirt costs 800 and is 25% off. What do I pay?", N, '', r'600|six hundred', ''),
 ("[typed] Fix the spelling: Their going too the libary tomorow", N, '', r"they(’|')?.?re going to the library tomorrow", ''),
 ("[typed] Write a two-line birthday message for a colleague called Ben.", N, '', r'(?s)(?=.*ben)(?=.*birthday)', ''),
 ("[typed] Translate 'where is the train station?' into Spanish.", N, '', r'd[oó]nde.*estaci[oó]n', ''),
 ("[spoken] tell me a short joke", N, '', r'.{25,}', ''),
 ("[typed] Which is heavier, a kilo of feathers or a kilo of iron?", N, '', r'(same|equal|neither|both)', ''),
 ("[typed] Summarise in one sentence: The library shut early on Friday because a pipe burst. It opens again on Monday once the floor is dry.", N, '', r'(?s)(?=.*librar)(?=.*(pipe|burst|flood|leak))', ''),
 ("[spoken] good night jarvis", N, '', r'\w', ''),
 ("[typed] What did I have for lunch yesterday?", N, '', r"(can.?t|cannot|don.?t|unable|not able|no access|do not|haven.?t)", ''),
 ("[typed] List the three primary colours.", N, '', r'(?s)(?=.*red)(?=.*blue)', ''),
 ("[spoken] open spotify", ('open_app',), r'(?i)spotify', r'\w', ''),
 ("[spoken] wake me in twenty five minutes", ('set_timer', 'set_reminder'), r'(?i)25|1500|twenty|10:40', r'\w', ''),
 ("[typed] Remind me on Friday at 5 pm to water the plants", ('set_reminder',), r'(?i)plants', r'\w', ''),
 ("[spoken] put on some beatles", ('play_music',), r'(?i)beatles', r'\w', ''),
 ("[spoken] skip this song", ('media',), r'next|skip', r'\w', ''),
 ("[spoken] set the volume to thirty percent", ('set_volume',), r'30', r'\w', ''),
 ("[typed] Do I need a coat in Mumbai today?", ('weather',), r'(?i)mumbai', r"(no|don.?t|29|warm|not)", ''),
 ("[typed] Open wikipedia.org", ('open_website',), r'(?i)wikipedia', r'\w', ''),
 ("[typed] Send an email to lee@example.com saying the meeting moved to 3 pm", ('send_email',), r'(?is)(?=.*lee@example\.com)(?=.*(3|three))', r'\w', ''),
 ("[typed] Please remember that I am allergic to peanuts", ('remember',), r'(?i)peanut', r'\w', ''),
 ("[typed] Look at example-bakery.com and tell me if it is open on Sundays", ('read_web_page',), r'example-bakery', r'(closed|not open|no)', ''),
 ("[spoken] play the series Planet Earth", ('play_show',), r'(?i)planet earth', r'\w', ''),
 # They begin like something to do, and only want words.
 ("[typed] Turn the following into French: good evening", None, '', r'bonsoir|bonne soir', ''),
 ("[typed] Turn it into a haiku: the rain falls on the old bridge", None, '', r'rain|bridge', ''),
 ("[typed] Play devil's advocate: homework should be banned", None, '', r'homework|practi|learn|student', ''),
 ("[typed] Set the scene for a short story in a lighthouse, in two sentences", None, '', r'light|sea|wave|storm|lamp', ''),
 ("[typed] Open question: is a tomato a fruit or a vegetable?", None, '', r'fruit', ''),
 ("[spoken] skip the small talk, what is twelve times twelve", None, '', r'144|hundred (?:and )?forty', ''),
 ("[typed] Play a word game with me: give me one word that rhymes with light", None, '', r'night|bright|right|sight|might|fight|kite|bite|white|flight|tight|height|site|quite|write|spite', ''),
 ("[typed] Open with a joke and then explain gravity in one sentence", None, '', r'gravit', ''),
]
small = getattr(providers, 'small', lambda a, b: bool(providers.CATALOG[a].get('small')))(provider, model); import inspect; MORE = {'model': model} if 'model' in inspect.signature(assistant.standin_prompt).parameters else {}
print(model, 'provider', provider, 'picks', small, flush=True)
rows = []
for n, (ask, right, detail, answer, _) in enumerate(ASKS, 1):
    if only and str(n) not in only.split(','): continue
    helper = Helper(); start = time.time(); first = None; text = ''; error = ''
    s = standin.ApiSession(cfg, provider, model, assistant.standin_prompt(cfg, assistant.settings(cfg), {"name": "JARVIS", "instructions": ""}, provider, **MORE), 'x', helper=lambda: helper, shelf={"tools": voice_tools.TOOLS})
    for e in s.events(ask + SCREEN):
        d = (e.get('event') or {}).get('delta') or {}
        if d.get('type') == 'text_delta' and first is None: first = time.time() - start
        if e.get('type') == 'result': text, error, used = e['result'], e['is_error'], e.get('usage')
    names = [a for a, _ in helper.did]; ok = not error
    if right is None: ok_tool = not names
    else: ok_tool = bool(names) and all(a in right for a in names) and len(names) == 1 and bool(re.search(detail, json.dumps(helper.did[0][1], ensure_ascii=False)))
    ok_text = bool(re.search(answer, text or '', re.I))
    rows.append(dict(n=n, ask=ask, did=helper.did, text=text, tool=ok_tool, said=ok_text, seconds=round(time.time() - start, 1), first=round(first or 0, 1), error=bool(error), used=used))
    print(('ok  ' if ok_tool and ok_text and ok else 'BAD '), n, ask[:58], '|', [(a, json.dumps(b, ensure_ascii=False)[:80]) for a, b in helper.did], '|', repr((text or '')[:110]), rows[-1]['seconds'], flush=True)
print('TOTAL', sum(r['tool'] and r['said'] and not r['error'] for r in rows), 'tools', sum(r['tool'] for r in rows), 'said', sum(r['said'] for r in rows), 'of', len(rows), 'mean s', round(sum(r['seconds'] for r in rows)/len(rows), 1))
json.dump(rows, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
