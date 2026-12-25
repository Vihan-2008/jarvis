"""Does the JARVIS people already have update itself to this one, and come back when that fails?

    python scripts/update_from_release_check.py --package dist/JARVIS-windows.zip [--from v1.3.1] [--shots folder]

Installs a published release as a person would, in a temporary folder, and has THAT version's own update helper install
four updates: two that stop while the window program is being replaced (with an error, and killed), one that never
starts (after each the old version must be there and answer), and the package given here (it must answer, be the new
version, have the package's own window program with its icon, and open in its own window).

It stops whatever JARVIS runs and uses the usual port, so it only runs on GitHub's machines.
"""
from __future__ import annotations

import argparse
import hashlib
import json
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


SWAP = ("installer/windows/install.ps1" if WINDOWS else "installer/mac/install.sh", "    Move-Folder $Fresh $target\n" if WINDOWS else '    if [ "$app_ready" != there ]; then\n')
THERE = "    if ($want -and (Get-FirstLine (Join-Path $target 'resources" if WINDOWS else '  if [ -n "$desktop" ] && [ "$(head -n 1 "$resources/jarvis-desktop"'      # (is this window program there already?)
STOPS = {"an error": "    if ($Name -eq 'desktop') { throw 'stopped by the check' }\n" if WINDOWS else "    fail 'stopped by the check'\n",
         "a kill": "    if ($Name -eq 'desktop') { Stop-Process -Id $PID -Force }\n" if WINDOWS else "    kill -9 $$\n"}


def stopping(package: Path, target: Path, how: str) -> Path:
    """The same package, whose installer ends while it replaces the window program: the old one is away already. It
    replaces it even when both versions have the same one, as 1.3.1 and 1.3.2 do."""
    changed = 0
    with zipfile.ZipFile(package) as old, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        for info in old.infolist():
            data = old.read(info)
            if info.filename.endswith(Path(SWAP[0]).name):
                text = data.replace(b"\r\n", b"\n")
                if text.count(SWAP[1].encode()) == text.count(THERE.encode()) == 1:
                    data, changed = text.replace(SWAP[1].encode(), (STOPS[how] + SWAP[1]).encode()), changed + 1
                    data = data.replace(THERE.encode(), THERE.replace("if (", "if ($false -and ", 1).replace("if [", "if false && [", 1).encode())
            new.writestr(info, data)
    check(changed == 1, f"(a package whose installer ends with {how} was made)")
    return target


def parts(program: Path) -> dict[str, str]:
    """What an update has to bring along in the window program: fingerprints of its marker and of what holds its icon and texts."""
    names = ("JARVIS.exe", "resources/jarvis-desktop") if WINDOWS else ("Contents/Info.plist", "Contents/Resources/AppIcon.icns", "Contents/Resources/jarvis-desktop")
    return {name: hashlib.sha256((program / name).read_bytes()).hexdigest()[:16] if (program / name).is_file() else "not there" for name in names}


def program_in(package: Path, folder: Path) -> Path:
    """The window program a package holds, unpacked with the package's own unpacker."""
    installer = update_helper.unpack(package, folder / "package")
    runtime = installer.parent / "runtime"
    pack = runtime / ("desktop.pack" if WINDOWS else f"desktop-{os.uname().machine}.pack")
    subprocess.run([sys.executable, "-I", str(runtime / "unpack.py"), str(pack), str(folder / "program")], check=True, timeout=600)
    return folder / "program" if WINDOWS else folder / "program" / "JARVIS.app"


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
    parser.add_argument("--from", dest="tag", default="v1.3.1")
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

    def program() -> Path:
        return app / "runtime" / "desktop" if WINDOWS else Path(window_check.bundle(app))

    before, wanted = parts(program()), parts(program_in(package, tmp / "wanted"))
    print("        the window program of", old, before, "and of", new, wanted, flush=True)
    try:
        for how in STOPS:
            check(update(stopping(package, tmp / "stopping.zip", how), new, "window") != 0, f"an update that ends with {how} while the window program is replaced is reported as failed")
            check(update_helper.installed_version(app) == old, f"{old} is still what is installed")
            check(update_helper.wait_answering(120), f"{old} answers after {how}")
            there = parts(program())
            print("        its window program is", "the old one" if there == before else "the new one" if there == wanted else f"not whole: {there}", flush=True)
            if WINDOWS and how == "a kill" and set(there.values()) == {"not there"}:      # (Windows cannot swap two folders in one step)
                print("        killed just between the two moves: JARVIS runs in a browser's window until an installer has run again", flush=True)
            else:
                check(there in (before, wanted), "and JARVIS's window program is whole")
            stop(app, state)
        check(update(broken(package, tmp / "broken.zip"), BROKEN, "background") != 0, "an update that never starts is reported as failed")
        check(update_helper.installed_version(app) == old, f"{old} was put back")
        check(update_helper.wait_answering(120), f"{old} answers again")
        check(shell_program(app).exists(), "(the new window program is still there, beside the old version)")
        stop(app, state)
        window_check.open_it(app)
        check(update_helper.wait_answering(120), f"and {old} opens from its icon")
        shots = Path(args.shots).resolve() if args.shots else None
        if not WINDOWS:
            window_check.everyday_page(app)              # (who updates has used JARVIS before)
            pulls = window_check.Pulls("after the update", shot=str(shots / "mac-pulled-update.png") if shots else "")
        done = update(package, new, "window")
        followed = WINDOWS or pulls.finish()
        check(done == 0, f"{old} updated itself to {new}")
        check(update_helper.installed_version(app) == new and update_helper.answering(), f"{new} answers")
        check(parts(program()) == wanted, f"with the window program of {new}, its icon and its texts: {parts(program())}")
        shot = str(Path(args.shots).resolve() / f"after-update-{'windows' if WINDOWS else 'mac'}.png") if args.shots else ""
        check(window_check.main(["--app-dir", str(app), "--no-open", *(["--shot", shot] if shot else [])]) == 0, "and its window opened by itself after the update")
        if not WINDOWS:
            check(followed, "it can be moved by its top bar right after the update")
            check(window_check.quit_it(app), "Quit closes it")
            again = window_check.Pulls("updated, quit and reopened", shot=str(shots / "mac-pulled-reopened.png") if shots else "")
            window_check.open_it(app)
            check(again.finish(), "and it can be moved after it was quit and opened again")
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
