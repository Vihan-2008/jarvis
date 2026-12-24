"""JARVIS on a computer without Git, Node.js, Python or any AI: does everything it says it fetches by itself really come and work?

    python scripts/bare_computer_check.py

For GitHub's machines (.github/workflows/tests.yml), one Windows and one Mac: real downloads of about 200 MB, everything in a
temporary folder. The computer's own Git, Node.js and Python are treated as missing. The AI's program is started with a
model of 19 MB instead of the real one of 2.8 GB: what is checked is that it runs here and answers JARVIS, not what it says.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
HOME = Path(tempfile.mkdtemp(prefix="jarvis-bare-"))
os.environ.update(JCC_STATE_DIR=str(HOME / "state"), JCC_VAULT=str(HOME / "vault"), JCC_JOBS_ROOT=str(HOME / "jobs"), JCC_PROJECTS_ROOT=str(HOME / "projects"),
                  JCC_VOICE_STATE=str(HOME / "state"), JCC_NO_CREDMAN="1", JCC_NO_LOCAL_CONFIG="1")
os.environ.pop("JCC_NO_FETCH", None)
if os.name == "nt":
    windows = os.environ["SystemRoot"]
    os.environ["PATH"] = os.pathsep.join((windows + r"\System32", windows, windows + r"\System32\WindowsPowerShell\v1.0"))
else:
    os.environ["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"

from jcc import config, ownai, ownvoice, providers, skills, toolbox, workspace  # noqa: E402

TINY = ("https://huggingface.co/ggml-org/tiny-llamas/resolve/99dd1a73db5a37100bd4ae633f4cfce6560e1567/", "stories15M-q4_0.gguf", 19077344,
        "6151b1929d7f5aa3385d9ddef3393e55587c0a55de661562322bc51dfda93a04", 0)
problems = []


def step(name, work) -> None:
    began = time.monotonic()
    try:
        print(f"OK    {name}: {work()} ({time.monotonic() - began:.0f} s)", flush=True)
    except Exception as problem:  # noqa: BLE001 - every step is tried, then all problems are said together
        problems.append(name)
        print(f"FAIL  {name}: {type(problem).__name__}: {problem}", flush=True)
        traceback.print_exc()


def run(*command, cwd=None) -> str:
    found = shutil.which(command[0] + (".cmd" if os.name == "nt" and command[0] == "npm" else ""))
    done = subprocess.run([found or command[0], *command[1:]], cwd=cwd, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    if done.returncode:
        raise RuntimeError(f"{' '.join(command)} ({found}) ended with {done.returncode}: {(done.stderr or done.stdout)[-600:]}")
    return (done.stdout or done.stderr).strip()


def main() -> int:
    toolbox.own = lambda tool: False                      # (GitHub's machines have them; a new computer does not)
    cfg = config.load()
    toolbox.use()

    def project(kind):
        def make():
            made = workspace.create(cfg, "Try " + kind, kind)
            return made.get("path") or made
        return make
    step("a new project (Git comes by itself)", project("any"))
    step("a new Node.js project (Node.js comes by itself)", project("node"))

    def tools():
        for tool in ("git", "node", "npm"):
            if not str(shutil.which(tool)).startswith(str(toolbox.folder())):
                raise RuntimeError(f"{tool} is found at {shutil.which(tool)}, not among JARVIS's own")
        return ", ".join((run("git", "--version"), "node " + run("node", "--version"), "npm " + run("npm", "--version")))
    step("the tools run from where JARVIS put them", tools)

    def git():
        place = HOME / "clone"
        run("git", "clone", "--depth", "1", "https://github.com/octocat/Hello-World", str(place))        # (over the internet: its own certificates and helpers)
        run("git", "worktree", "add", str(HOME / "tree"), "-b", "try", cwd=place)
        (HOME / "tree" / "new.txt").write_text("new", "utf-8")
        run("git", "add", "-A", cwd=HOME / "tree")
        run("git", "-c", "user.name=JARVIS", "-c", "user.email=jarvis@localhost", "commit", "-m", "new", cwd=HOME / "tree")
        return run("git", "log", "--oneline", "-1", cwd=HOME / "tree")
    step("Git copies a project from the internet, and keeps a change apart", git)

    def python():
        name = "python" if os.name == "nt" else "python3"
        return run(name, "-c", "import sys, venv, sqlite3, ssl; print(sys.version.split()[0], sys.executable)")
    step("Python for a project's checks", python)

    def scanner():
        if not toolbox.scanner_can():
            raise RuntimeError("this Python cannot hold the scanner")
        skill = HOME / "skill"
        skill.mkdir()
        (skill / "SKILL.md").write_text("---\nname: tidy-notes\ndescription: Tidies notes into short lists.\n---\n\nTurn long notes into short lists.\n", "utf-8")
        os.environ["PATH"] = os.pathsep.join(p for p in os.environ["PATH"].split(os.pathsep) if not shutil.which("skillspector", path=p))
        return str(skills.scan(skill))[:200]
    step("the scanner for new skills comes by itself and scans one", scanner)

    def own_ai():
        if ownvoice.machine() not in ownai.ENGINES:
            if not ownai.why_not():
                raise RuntimeError("it is not said why this computer cannot have it")
            return "not for this computer, and said so: " + ownai.why_not()
        ownai.MODELS = {"tiny": TINY}
        providers.fetch_own(cfg)
        ownai._job["thread"].join(300)
        now = ownai.status(cfg)
        if not now["ready"]:
            raise RuntimeError(now["error"] or "it did not come")
        began = time.monotonic()
        try:
            said = "".join(piece.get("text", "") for piece in providers.stream(cfg, "own", "tiny", [{"role": "user", "content": "Once upon a time"}], max_tokens=24))
            if not said.strip():
                raise RuntimeError("it said nothing")
            return f"started and answered in {time.monotonic() - began:.1f} s{' (without the graphics chip)' if ownai._run.get('chip_only') else ''}: {said.strip()[:80]!r}"
        finally:
            ownai.close(cfg)
            if ownai.running():
                raise RuntimeError("it is still running after JARVIS ended it")
    step("the AI on this computer comes, starts, answers and ends", own_ai)
    shutil.rmtree(HOME, ignore_errors=True)
    print("everything came by itself and works" if not problems else "not working: " + "; ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
