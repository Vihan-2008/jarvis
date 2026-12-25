"""The tests. They never read one PC's own settings (config/local.toml)."""
import os

os.environ.setdefault("JCC_NO_LOCAL_CONFIG", "1")
os.environ["JCC_NO_CREDMAN"] = "1"                 # never the PC's real saved keys, also in what a test clears up after itself
os.environ.setdefault("JCC_NO_LOCAL_AI", "1")     # never ask the real Ollama or LM Studio of this computer
os.environ.setdefault("JCC_NO_DUCKING", "1")      # never turn the PC's real sound down
os.environ.setdefault("JCC_NO_WINDOW_FIND", "1")  # never look for, or bring forward, the real app's window

os.environ.setdefault("JCC_NO_SHELL", "1")        # never start JARVIS's own app window program, where this copy has it

# On GitHub's machines a run that hangs is cut off with nothing said. There, every thread's place is written out after
# 28 minutes (a slow Windows machine takes 20 for the whole suite), and the run stops, so a hang says where it is.
if os.environ.get("GITHUB_ACTIONS") == "true":
    import faulthandler
    import sys
    faulthandler.dump_traceback_later(1700, exit=True, file=sys.stderr)
"""Every test runs away from the real app: nothing here may read or write JARVIS's own folders on this PC."""
import atexit
import os
import shutil
import tempfile

# The assistant's tools look in JARVIS's state folder for "stop was pressed" (and keep a few small files there). A test
# that makes those tools without saying where would look in the real app's folder, and fail whenever its owner had
# pressed stop there. Tests that have a folder of their own (tests/helpers.py) name it themselves.
if "JCC_VOICE_STATE" not in os.environ:
    _folder = tempfile.mkdtemp(prefix="jcc-test-voice-")
    os.environ["JCC_VOICE_STATE"] = _folder
    atexit.register(shutil.rmtree, _folder, ignore_errors=True)

# Which Obsidian vaults this PC has is its owner's business: tests find none, unless they bring a list of their own.
if "JCC_OBSIDIAN_HOME" not in os.environ:
    _vaults = tempfile.mkdtemp(prefix="jcc-test-obsidian-")
    os.environ["JCC_OBSIDIAN_HOME"] = _vaults
    atexit.register(shutil.rmtree, _vaults, ignore_errors=True)

# Deleting a chat also deletes what Claude Code and Codex recorded of its work: tests have pretend records, never the real ones.
if "JCC_AGENT_HOMES" not in os.environ:
    _homes = tempfile.mkdtemp(prefix="jcc-test-agents-")
    os.environ["JCC_AGENT_HOMES"] = _homes
    atexit.register(shutil.rmtree, _homes, ignore_errors=True)


def _agents_present() -> None:
    """Tests that start a job stand in for the coding agent itself, so they must not depend on whether Claude Code or
    Codex happens to be installed on the machine running them. Where one is missing, it still counts as installed."""
    from jcc import agents
    real = agents.available

    def available(agent):
        return real(agent) or bool(agent.enabled and str(agent.command[0]) in ("claude", "codex"))

    agents.available = available


_agents_present()


def _no_real_mute() -> None:
    """Whether Windows has the real microphone muted differs from one machine to the next: tests are told it is not known.
    Tests of that code stand in for it themselves."""
    from jcc import sound
    sound.real_mic_muted = sound.mic_muted
    sound.mic_muted = lambda cfg: None


_no_real_mute()


def _no_real_mac() -> None:
    """On a Mac, JARVIS can look at the real windows, press real keys and move the real pointer (jcc/macax.py). No test may:
    asked for the real Mac, a test is told there is none. Tests of that code bring a stand-in of their own."""
    from jcc import macax

    def mac():
        raise OSError("tests never touch the real Mac")

    macax.mac = mac


_no_real_mac()

from tests import realdata  # noqa: E402,F401 - (last: it refuses any change to the real keys, registry and folders of this computer)
