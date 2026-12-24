"""Does the JARVIS people already have update itself to this one, and come back when that fails?

    python scripts/update_from_release_check.py --package dist/JARVIS-windows.zip [--from v1.2.0] [--shots folder]

Installs a published release as a person would, in a temporary folder, and has THAT version's own update helper install
two updates: one that never starts (the old version must come back and answer, opened from its icon too), and the
package given here (it must answer, be the new version and open in its own window). Then it is uninstalled.

It stops whatever JARVIS runs and uses the usual port, so it only runs on GitHub's machines.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import window_check  # noqa: E402
from jcc import update_helper, updates  # noqa: E402

WINDOWS = sys.platform == "win32"
NAME = "JARVIS-windows.zip" if WINDOWS else "JARVIS-mac.zip"
BROKEN = "99.0.0"


def check(good: bool, what: str) -> None:
    print(("ok      " if good else "FAILED  ") + what, flush=True)
    if not good:
        raise SystemExit(1)


def run(argv: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    print("\n".join("        " + line for line in (done.stdout + done.stderr).splitlines()[-25:]), flush=True)
    return done


def broken(package: Path, target: Path) -> Path:
    """The same package as a version whose service never starts."""
    with zipfile.ZipFile(package) as old, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info)
            name = "/" + info.filename
            if name.endswith("/VERSION") and name.count("/") == min(n.count("/") + 1 for n in old.namelist() if ("/" + n).endswith("/VERSION")):
                data = (BROKEN + "\n").encode()
            elif name.endswith("/jcc/__main__.py"):
                data = b"raise SystemExit('this version never starts')\n"
            new.writestr(info, data)
    return target


def version_in(package: Path) -> str:
    with zipfile.ZipFile(package) as z:
        return z.read(min((n for n in z.namelist() if ("/" + n).endswith("/VERSION")), key=lambda n: n.count("/"))).decode().strip()


def shell_program(app: Path) -> Path:
    return app / "runtime" / "desktop" / "JARVIS.exe" if WINDOWS else Path(window_check.bundle(app), "Contents", "Resources", "jarvis-desktop")


def stop(app: Path, state: Path) -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/F", "/IM", "JARVIS.exe"], capture_output=True)
    else:
        subprocess.run(["pkill", "-f", window_check.bundle(app) + "/Contents/MacOS/JARVIS"], capture_output=True)
    update_helper.stop(app, state)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--from", dest="tag", default="v1.2.0")
    parser.add_argument("--shots", default="")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("This check stops the JARVIS that is running, so it only runs on GitHub's machines.")
        return 2
    package, tmp = Path(args.package).resolve(), Path(tempfile.mkdtemp(prefix="jarvis-from-release-"))
    if not WINDOWS:
        tmp = tmp.resolve()
    app, old_zip = tmp / "JARVIS", tmp / "old.zip"
    state = Path(os.environ["LOCALAPPDATA"], "JarvisCommand") if WINDOWS else Path.home() / "Library" / "Application Support" / "JarvisCommand"

    address = f"https://github.com/{updates.repo_name(updates.DEFAULTS['repo'])}/releases/download/{args.tag}/{NAME}"
    print("Fetching", address, flush=True)
    urllib.request.urlretrieve(address, old_zip)
    old, new = version_in(old_zip), version_in(package)
    check("v" + old == args.tag, f"the published package is {old}; the new one is {new}")
    installer = update_helper.unpack(old_zip, tmp / "old")
    if WINDOWS:
        install = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(installer), "-Quiet", "-InstallDir", str(app), "-Vault", str(tmp / "Vault"),
                   "-ShortcutDir", str(tmp / "Links"), "-NoObsidian"]
    else:
        install = ["/bin/bash", str(installer), "--quiet", "--no-obsidian", "--no-wake-word", "--no-login", "--install-dir", str(app), "--bundle-dir", str(tmp / "Apps"),
                   "--vault", str(tmp / "Vault")]
    check(run(install, installer.parent).returncode == 0, f"{old} is installed")
    update_helper.start(app, "background")
    check(update_helper.wait_answering(120), f"{old} answers")

    def update(zip_path: Path, version: str, start: str) -> int:
        """As jcc/updates.py of the installed version starts it: its own helper, from a copy, on its own Python."""
        helper = tmp / "update_helper.py"
        helper.write_bytes((app / "jcc" / "update_helper.py").read_bytes())
        python = (app / ".python").read_text("utf-8").strip()
        return run([python, "-I", str(helper), "--package", str(zip_path), "--sha256", hashlib.sha256(zip_path.read_bytes()).hexdigest(), "--version", version,
                    "--app-dir", str(app), "--state", str(state), "--start", start], tmp).returncode

    try:
        check(update(broken(package, tmp / "broken.zip"), BROKEN, "background") != 0, "an update that never starts is reported as failed")
        check(update_helper.installed_version(app) == old, f"{old} was put back")
        check(update_helper.wait_answering(120), f"{old} answers again")
        check(shell_program(app).exists(), "(the new window program is still there, beside the old version)")
        stop(app, state)
        window_check.open_it(app)
        check(update_helper.wait_answering(120), f"and {old} opens from its icon")
        check(update(package, new, "window") == 0, f"{old} updated itself to {new}")
        check(update_helper.installed_version(app) == new and update_helper.answering(), f"{new} answers")
        check(shell_program(app).exists(), "with its own window program")
        shot = str(Path(args.shots).resolve() / f"after-update-{'windows' if WINDOWS else 'mac'}.png") if args.shots else ""
        check(window_check.main(["--app-dir", str(app), "--no-open", *(["--shot", shot] if shot else [])]) == 0, "and its window opened by itself after the update")
        left = window_check.left_over()
        check(not left, f"and no browser window of {old} is left" + (f": {left}" if left else ""))
        if WINDOWS:
            link = str(tmp / "Links" / "JARVIS.lnk").replace("'", "''")
            target = window_check.powershell(f"(New-Object -ComObject WScript.Shell).CreateShortcut('{link}').TargetPath").strip()
            check(Path(target).name == "JARVIS.exe", f"the shortcut {old} made opens it: {target}")
    except SystemExit:
        log = state / "update.log"
        print(log.read_text("utf-8", errors="replace")[-6000:] if log.exists() else "(no update log)")
        raise
    remove = (["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(app / "uninstall.ps1"), "-Quiet"] if WINDOWS else
              ["/bin/bash", str(app / "uninstall.sh"), "--quiet", "--install-dir", str(app)])
    check(run(remove, tmp).returncode == 0, "uninstalled")
    time.sleep(3)
    check(not (app / "jcc").exists() and not update_helper.answering(), "nothing of it is left, and it no longer runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
