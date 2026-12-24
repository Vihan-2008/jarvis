"""Runs one part of the Python tests, so that several computers can share them: python scripts/test_part.py 2/4

Every test file is in exactly one part. The slow ones are dealt out first, so the parts take about as long.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Seconds on GitHub's Windows machines (24 Dec 2026), for the files that take more than a few; the rest count as SMALL.
SLOW = {"test_installers": 150, "test_workspace": 33, "test_job_answer": 30, "test_mini": 27, "test_reviewer": 26,
        "test_delivery": 24, "test_phone_setup": 23, "test_projects": 19, "test_reliability": 17, "test_speech": 15,
        "test_assistant_features": 14, "test_assistant_voice": 13, "test_work_api": 12, "test_wake": 11}
SMALL = 3
FIRST = ("test_window_opens",)      # always in part 1: the only one JARVIS's window program is made ready for


def parts(names: list[str], count: int) -> list[list[str]]:
    dealt: list[list[str]] = [[] for _ in range(count)]
    load = [0] * count
    for name in sorted(names, key=lambda n: (n not in FIRST, -SLOW.get(n, SMALL), n)):
        at = 0 if name in FIRST else load.index(min(load))
        dealt[at].append(name)
        load[at] += SLOW.get(name, SMALL)
    return dealt


def main() -> int:
    part, count = (int(n) for n in sys.argv[1].split("/"))
    if not 1 <= part <= count:
        raise SystemExit("Say which part of how many, such as 2/4.")
    sys.path.insert(0, str(ROOT))
    names = [p.stem for p in (ROOT / "tests").glob("test_*.py")]
    mine = sorted(parts(names, count)[part - 1])
    print(f"Part {part} of {count}: {len(mine)} of {len(names)} test files", flush=True)
    tests = unittest.defaultTestLoader.loadTestsFromNames([f"tests.{name}" for name in mine])
    done = unittest.TextTestRunner(verbosity=2).run(tests)
    from tests import realdata
    if realdata.REFUSED:
        print("FAILED (a test tried to change real data on this computer: see REFUSED below)", flush=True)
    return 0 if done.wasSuccessful() and not realdata.REFUSED else 1


if __name__ == "__main__":
    raise SystemExit(main())
