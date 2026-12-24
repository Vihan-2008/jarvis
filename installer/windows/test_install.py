"""Build the Windows installer and use it for real, inside one temporary folder, then remove that folder.

    python installer/windows/test_install.py

Exits non-zero on the first failure, so CI can run it. What it does:

1. Builds JARVIS-Setup.exe and JARVIS-windows.zip into the temporary folder.
2. Unpacks the Setup.exe with its own "extract only" switch (/C), which installs nothing.
3. Runs that install.ps1 with -Quiet, an install folder, a vault and a shortcut folder all in the temporary folder.
4. Checks the files, ".python", the shortcut, config/local.toml, the vault's notes, and that the installed copy runs
   (`python -m jcc --help` and `python -m jcc usage`, which start nothing) with every app folder in the temporary
   folder too.
5. Installs again as an upgrade, and checks that local.toml and a file of the person's own survived while a file the
   old version shipped and the new one does not was removed.
6. Runs the uninstaller and checks that the app and the shortcut are gone and the vault is still there.

It never touches the real Desktop, Start menu, app data or vault: every place the installer or the app would write
to is pointed into the temporary folder.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build  # noqa: E402

POWERSHELL = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]


class Failed(Exception):
    pass


def check(condition: bool, what: str) -> None:
    if not condition:
        raise Failed(what)
    print(f"  ok  {what}")


def run(argv: list[str], env: dict, cwd: Path | None = None, timeout: int = 300) -> str:
    done = subprocess.run(argv, env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          encoding="utf-8", errors="replace")
    output = (done.stdout or "") + (done.stderr or "")
    if done.returncode != 0:
        raise Failed(f"{' '.join(map(str, argv))} exited with {done.returncode}:\n{output}")
    return output


def shortcut(link: Path, env: dict) -> tuple[str, str, str]:
    """A shortcut's target, arguments and start-in folder, read through the same Windows object that made it."""
    script = ("$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:JARVIS_LINK); "
              "Write-Output $l.TargetPath; Write-Output $l.Arguments; Write-Output $l.WorkingDirectory")
    lines = run(POWERSHELL + ["-Command", script], {**env, "JARVIS_LINK": str(link)}).splitlines()
    return lines[0].strip(), lines[1].strip(), lines[2].strip()


def main() -> int:
    if os.name != "nt":
        print("This test is for Windows.")
        return 1
    # (Its full name: Windows also knows a folder by a short name, C:\\Users\\RUNNER~1, and the two must compare as equal.)
    tmp = Path(os.path.realpath(tempfile.mkdtemp(prefix="jarvis-install-test-")))
    try:
        test(tmp)
    except Failed as problem:
        print(f"FAILED: {problem}")
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("The Windows installer test passed.")
    return 0


def test(tmp: Path) -> None:
    dist, payload = tmp / "dist", tmp / "payload"
    app, vault, links, state = tmp / "app", tmp / "vault", tmp / "links", tmp / "state"
    env = {**os.environ, "JCC_STATE_DIR": str(state), "JCC_VAULT": str(vault), "JCC_JOBS_ROOT": str(tmp / "jobs"),
           "JCC_PROJECTS_ROOT": str(tmp / "projects"), "JCC_VOICE_STATE": str(state),
           "JCC_NO_CREDMAN": "1", "JCC_NO_SCREEN": "1"}
    env.pop("PYTHONPATH", None)

    print("Building the packages")
    zip_path = build.build_zip(dist)
    setup = build.build_setup(dist, zip_path)
    check(setup.is_file() and setup.stat().st_size > zip_path.stat().st_size * 0.8, "JARVIS-Setup.exe was made")
    names = zipfile.ZipFile(zip_path).namelist()
    check("install.ps1" in names and "uninstall.ps1" in names and "jcc/firstrun.py" in names, "the zip has install.ps1 and the app")
    check(not any(n.startswith(("tests/", "installer/", ".github/", "website/")) or n in ("LEDGER.md", "scripts/deploy.py", "config/local.toml")
                  for n in names), "the zip leaves out tests, installers, CI, the ledger, deploy.py and local.toml")
    check(b"asInvoker" in setup.read_bytes(), "JARVIS-Setup.exe asks for no administrator rights")

    print("Unpacking JARVIS-Setup.exe (extract only, nothing runs)")
    subprocess.run([str(setup), "/C", f"/T:{payload}"], check=True, timeout=120)
    inside = {p.relative_to(payload).as_posix() for p in payload.rglob("*") if p.is_file()}
    check(inside == {n for n in names if not n.endswith("/")}, "the Setup.exe holds exactly the zip")

    # (No -Python: the package's own Python is used, as for anyone who has never installed Python.)
    install = POWERSHELL + ["-File", str(payload / "install.ps1"), "-Quiet", "-InstallDir", str(app), "-Vault", str(vault),
                            "-ShortcutDir", str(links), "-NoObsidian"]
    print("Installing")
    print(run(install, env))
    check((app / "jcc" / "__init__.py").is_file() and (app / "config" / "default.toml").is_file(), "the app's files were copied")
    check(not (app / "tests").exists() and not (app / "scripts" / "deploy.py").exists() and not (app / "LEDGER.md").exists(),
          "nothing left out of the package was installed")
    pythonw = (app / ".python").read_text("utf-8").strip()
    check(Path(pythonw).is_file() and Path(pythonw).name.lower() in ("pythonw.exe", "python.exe"), f".python names {pythonw}")
    check(Path(pythonw).resolve().is_relative_to((app / "runtime" / "python").resolve()), "it runs on the Python the package carries")
    check((app / "runtime" / "python" / ".jarvis-runtime").is_file(), "the carried Python is marked with its version")
    check((app / "uninstall.ps1").is_file(), "uninstall.ps1 is in the install folder")
    check((app / "jarvis.ico").is_file(), "the icon was written")
    target, arguments, start_in = shortcut(links / "JARVIS.lnk", env)
    program = app / "runtime" / "desktop" / "JARVIS.exe"
    check(program.is_file(), "JARVIS's own window program is in place")
    check((app / "jcc" / "window" / "main.js").is_file(), "and so is what it shows")
    check(Path(target) == program and arguments == "", "the shortcut opens that program")
    check(Path(start_in) == app, "the shortcut starts in the install folder")
    local = tomllib.loads((app / "config" / "local.toml").read_text("utf-8"))
    check(local["paths"]["vault"] == str(vault), "config/local.toml names the vault")
    for note in ("Start here.md", "Inbox.md", "Dashboard.md", "System/JARVIS Guide.md", ".obsidian/app.json"):
        check((vault / note).is_file(), f"the vault has {note}")
    check((state / "settings-schema.json").is_file(), "the app's data went to the temporary data folder")

    print("Running the installed copy")
    python = str(Path(pythonw).with_name("python.exe")) if Path(pythonw).with_name("python.exe").is_file() else pythonw
    help_text = run([python, "-m", "jcc", "--help"], env, cwd=app)
    check("setup-vault" in help_text, "python -m jcc --help works from the installed copy")
    where = run([python, "-c", "import jcc; print(jcc.__file__)"], env, cwd=app).strip()
    check(Path(where).parent == app / "jcc", "the installed copy is the one that runs")
    run([python, "-m", "jcc", "usage"], env, cwd=app)
    check(True, "python -m jcc usage works from the installed copy")

    print("Upgrading over the existing install")
    settings = app / "config" / "local.toml"
    settings.write_text(settings.read_text("utf-8") + "\n[safety]\nprivate_terms = [\"kept-term\"]\n", "utf-8")
    (app / "my own notes.txt").write_text("mine", "utf-8")
    (app / "jcc" / "retired_module.py").write_text("# shipped by an older version", "utf-8")
    with open(app / ".jarvis-files", "a", encoding="utf-8") as f:
        f.write("jcc\\retired_module.py\r\n")
    # As version 1.0 left it: no window program, and a shortcut that starts Python.
    shutil.rmtree(app / "runtime" / "desktop")
    run(POWERSHELL + ["-Command", "$l = (New-Object -ComObject WScript.Shell).CreateShortcut($env:JARVIS_LINK); $l.TargetPath = $env:JARVIS_PYTHON; "
                      "$l.Arguments = '-m jcc.desktop'; $l.Save()"], {**env, "JARVIS_LINK": str(links / "JARVIS.lnk"), "JARVIS_PYTHON": pythonw})
    print(run(install + ["-NoShortcuts"], env))
    check(program.is_file(), "an update from a version without the window program brings it")
    check(Path(shortcut(links / "JARVIS.lnk", env)[0]) == program, "and the shortcut that was there now opens it")
    made = program.stat().st_mtime_ns
    print(run(install, env))
    check(program.stat().st_mtime_ns == made, "the same window program is not unpacked again")
    local = tomllib.loads(settings.read_text("utf-8"))
    check(local["safety"]["private_terms"] == ["kept-term"] and local["paths"]["vault"] == str(vault), "config/local.toml survived the upgrade")
    check((app / "my own notes.txt").read_text("utf-8") == "mine", "a file of the person's own survived the upgrade")
    check(not (app / "jcc" / "retired_module.py").exists(), "a file only the older version shipped was removed")
    check((links / "JARVIS.lnk").is_file(), "the shortcut is still there")

    print("Updating it with JARVIS's own install helper, as an automatic update does")
    sys.path.insert(0, str(build.REPO))
    from jcc import update_helper

    def repackaged(source: Path, target: Path, version: str, installer_text: str | None = None) -> str:
        """The release package with another version number (and, to make it fail, another installer)."""
        with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
            for info in old.infolist():
                data = old.read(info)
                if info.filename == "VERSION":
                    data = (version + "\n").encode()
                elif info.filename == "install.ps1" and installer_text is not None:
                    data = installer_text.encode()
                new.writestr(info, data)
        return hashlib.sha256(target.read_bytes()).hexdigest()

    def helper_run(argv, **kw):                                      # (nothing of JARVIS runs in this test: none is listed)
        if argv[:1] == ["powershell"] and "-Command" in argv:
            return subprocess.CompletedProcess(argv, 0, "", "")
        return subprocess.run(argv, **kw)

    next_zip, broken_zip = tmp / "next.zip", tmp / "broken.zip"
    sha = repackaged(zip_path, next_zip, "9.9.9")
    result = update_helper.run_update(next_zip, sha, "9.9.9", app, state, "none", run=helper_run, alive=lambda: False, pause=lambda s: None)
    check(result["ok"], f"the update went through: {result.get('problem')}")
    check((app / "VERSION").read_text("utf-8").strip() == "9.9.9", "the app is the new version")
    local = tomllib.loads(settings.read_text("utf-8"))
    check(local["safety"]["private_terms"] == ["kept-term"] and local["paths"]["vault"] == str(vault), "config/local.toml survived the update")
    check((app / "my own notes.txt").read_text("utf-8") == "mine", "a file of the person's own survived the update")
    check(len(list((state / "update-backups").glob("*.zip"))) == 1, "a copy of the version before was kept")

    sha = repackaged(zip_path, broken_zip, "9.9.10", "throw 'this installer fails'")
    result = update_helper.run_update(broken_zip, sha, "9.9.10", app, state, "none", run=helper_run, alive=lambda: False, pause=lambda s: None)
    check(not result["ok"] and result["rolled_back"], "an update whose installer fails is undone")
    check((app / "VERSION").read_text("utf-8").strip() == "9.9.9", "the version before it is back")
    check((app / "my own notes.txt").read_text("utf-8") == "mine", "and the person's own file is still there")

    print("Installing again from JARVIS's own Python, as JARVIS's update helper does (it runs on that Python, in this folder)")
    own = app / "runtime" / "python" / "python.exe"
    (app / "runtime" / "python" / ".jarvis-runtime").write_text("an older one\n", "utf-8")   # (so it wants to swap the Python running it)
    relay = "import subprocess, sys; sys.exit(subprocess.run(sys.argv[1:]).returncode)"
    done = subprocess.run([str(own), "-I", "-c", relay, *POWERSHELL, "-File", str(payload / "install.ps1"), "-Quiet", "-InstallDir", str(app),
                           "-Vault", str(vault), "-ShortcutDir", str(links), "-NoObsidian"], env=env, capture_output=True, text=True, timeout=900)
    check(done.returncode == 0, "the installer ran to the end, started from JARVIS's own Python: " + (done.stdout + done.stderr)[-1500:])
    marker = (app / "runtime" / "python" / ".jarvis-runtime").read_text("utf-8").strip()
    check("is in use" in done.stdout or marker != "an older one", "it swapped in its Python, or kept the one in use, instead of failing")
    check(own.is_file() and (app / "jcc" / "__init__.py").is_file(), "JARVIS's own Python and the app are in place")

    print("JARVIS-Setup.exe itself: over a JARVIS that is there, one that fails half-way, and a first install that fails")
    def run_setup(app: Path, vault: Path) -> int:
        options = f'-Quiet -NoObsidian -InstallDir "{app}" -Vault "{vault}" -ShortcutDir "{links}"'
        return subprocess.run([str(setup), "/Q"], env={**env, "JARVIS_SETUP_ARGS": options}, timeout=600).returncode

    before = (app / "VERSION").read_text("utf-8")
    (app / "my own notes.txt").write_text("mine", "utf-8")
    blocked = tmp / "a file"
    blocked.write_text("x", "utf-8")
    shutil.rmtree(app / "runtime" / "desktop" / "resources")                                   # (so that the window program is swapped too)
    check(run_setup(app, blocked / "vault") == 1, "Setup says so when it fails")
    check((app / "VERSION").read_text("utf-8") == before and program.is_file(), "the JARVIS that was there is back")
    check(not (app / "runtime" / "desktop" / "resources").exists(), "with the window program it had")
    check(not list((app / "runtime").glob("*.new*")) and not list((app / "runtime").glob("*.old*")), "and nothing half-done is left")
    check(run_setup(app, vault) == 0, "Setup updates the JARVIS that is there")
    check((app / "VERSION").read_text("utf-8").strip() == build.version(), "to the version it carries")
    check((app / "my own notes.txt").read_text("utf-8") == "mine", "and the person's own file is still there")
    check(run_setup(tmp / "second", blocked / "vault") == 1 and not (tmp / "second").exists(), "a first install that fails leaves nothing behind")

    print("Uninstalling")
    print(run(POWERSHELL + ["-File", str(app / "uninstall.ps1"), "-Quiet"], env))
    check(not app.exists(), "the install folder is gone")
    check(not (links / "JARVIS.lnk").exists(), "the shortcut is gone")
    check((vault / "Start here.md").is_file() and (vault / "Inbox.md").is_file(), "the vault and its notes are still there")
    check((state / "settings-schema.json").is_file(), "the app's data folder is still there")


if __name__ == "__main__":
    sys.exit(main())
