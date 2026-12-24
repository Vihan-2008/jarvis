"""Write jcc/scanner.lock: the exact parts of SkillSpector (NVIDIA's scanner for AI skills) that JARVIS installs for itself.

    python scripts/lock_scanner.py 2.14.0          (needs uv)

Every part is a ready-made wheel from PyPI for Windows and for both kinds of Mac, on Python 3.12, with its SHA-256.
Nothing that would have to be built on the owner's computer, and nothing whose fingerprint is not in the file, can be installed.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

COMPUTERS = {"win32": ("x86_64-pc-windows-msvc", r"win_amd64"), "darwin-arm64": ("aarch64-apple-darwin", r"macosx_\d+_\d+_(arm64|universal2)"),
             "darwin-x86_64": ("x86_64-apple-darwin", r"macosx_\d+_\d+_(x86_64|universal2|intel)")}

MARKS = {"win32": "sys_platform == 'win32'", "darwin-arm64": "(sys_platform == 'darwin' and platform_machine == 'arm64')",
         "darwin-x86_64": "(sys_platform == 'darwin' and platform_machine == 'x86_64')"}


def main(version: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        want = Path(folder) / "in.txt"
        want.write_text(f"skillspector=={version}\n", "utf-8")
        chosen: dict[str, set[str]] = {}
        for computer, (target, _) in COMPUTERS.items():
            said = subprocess.run(["uv", "pip", "compile", str(want), "--python-version", "3.12", "--python-platform", target, "--only-binary", ":all:",
                                   "--no-header", "--no-annotate", "-q"], capture_output=True, text=True, check=True).stdout
            for part in said.split():
                chosen.setdefault(part, set()).add(computer)

    def row(part: str) -> str:
        name, number = part.split("==")
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{number}/json", timeout=60) as answer:
            files = json.load(answer)["urls"]
        digests = []
        for computer in sorted(chosen[part]):
            fits = [f for f in files if f["packagetype"] == "bdist_wheel" and re.search(r"-(cp312-cp312|cp3\d?\d?-abi3|(py2\.)?py3-none|cp312-none)-", f["filename"])
                    and re.search(r"-any\.whl$|" + COMPUTERS[computer][1], f["filename"])]
            if not fits:
                raise SystemExit(f"{part} has no ready-made wheel for {computer}")
            digests += [f["digests"]["sha256"] for f in fits]
        only = "" if len(chosen[part]) == len(COMPUTERS) else " ; " + " or ".join(MARKS[c] for c in sorted(chosen[part]))
        return part + only + "".join(f" --hash=sha256:{d}" for d in sorted(set(digests)))

    with ThreadPoolExecutor(12) as many:
        rows = list(many.map(row, sorted(chosen)))
    target = Path(__file__).resolve().parent.parent / "jcc" / "scanner.lock"
    target.write_text("# Made by scripts/lock_scanner.py. SkillSpector and everything it needs, from PyPI.\n" + "\n".join(rows) + "\n", "utf-8", newline="\n")
    print(len(rows), "parts,", target.stat().st_size, "bytes")


if __name__ == "__main__":
    main(sys.argv[1])
