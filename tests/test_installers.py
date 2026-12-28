"""The installer packages: what goes in, what stays out, and that the Mac scripts are executable inside the zip.

These build the zips into a temporary folder and only read them, so they run on every system. The full Windows
install, which runs the installer for real, is installer/windows/test_install.py.
"""
import importlib.util
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load(relative: str, name: str):
    """An installer build script as a module (they live outside the jcc package, beside their installers)."""
    spec = importlib.util.spec_from_file_location(name, REPO / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git_works() -> bool:
    try:
        return subprocess.run(["git", "-C", str(REPO), "ls-files", "VERSION"], capture_output=True).returncode == 0
    except OSError:
        return False


LEFT_OUT = ("tests/", "installer/", "website/", ".github/")


class WindowProgram(unittest.TestCase):
    """An update leaves the window program that is there alone when its marker says the same (1.3.0 nearly went out with
    a new icon that nobody who updated would have got)."""
    MADE = (3, "acde776674a3e55f")          # (desktop_runtime.RECIPE, the fingerprint below)

    def test_a_changed_window_program_gets_a_new_marker(self):
        import hashlib
        import re
        runtime = load("installer/desktop_runtime.py", "jarvis_desktop_runtime")
        source = (REPO / "installer" / "desktop_runtime.py").read_text("utf-8")
        parts = [re.sub(r"(?m)^RECIPE = .*$", "", source).encode(), (REPO / "jcc" / "icon.py").read_text("utf-8").encode()]
        from jcc import icon
        parts += [picture.read_bytes() for picture in sorted(icon.ART.glob("*.png"))]
        found = hashlib.sha256(b"\0".join(hashlib.sha256(part).digest() for part in parts)).hexdigest()[:16]
        self.assertEqual((runtime.RECIPE, found), self.MADE, "What JARVIS's window program is made from has changed. Raise RECIPE in installer/desktop_runtime.py, so updates "
                         "bring the new one, and write both here. (Only the fingerprint, if the finished program is the same as before.)")


@unittest.skipUnless(git_works(), "the packages are built from the files git lists")
class OneAtATime(unittest.TestCase):
    """1.3.1 could begin two installers at once on a Mac, and each spoiled the other's work. The part that takes turns is run here
    as it stands in the installer, with a short stand-in for the work itself."""

    def script(self, folder: Path) -> list[str]:
        there = folder.as_posix()
        if os.name == "nt":
            text = (REPO / "installer" / "windows" / "install.ps1").read_text("utf-8")
            first = text[text.index("function Get-FirstLine"):text.index("function Get-RelativeFiles")]
            turns = text[text.index("$InstallDir = [IO.Path]::GetFullPath"):text.index("$upgrade = Test-Path")]
            made = folder / "turns.ps1"
            made.write_text("param($How)\n$ErrorActionPreference = 'Stop'\nSet-StrictMode -Version 2\n$Quiet = $true; $Friendly = $false\nfunction Say($t) { Write-Host $t }\n"
                            f"{first}\n$InstallDir = '{there}/app'\n$sourceDir = '{there}/new'\n{turns}\nSay WORKING; Start-Sleep 4\nif ($How -eq 'fails') {{ exit 1 }}\n"
                            "Copy-Item (Join-Path $sourceDir VERSION) $InstallDir -Force\n[IO.File]::WriteAllText($turnDone, $new)\nexit 0\n", "utf-8")
            return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(made)]
        text = (REPO / "installer" / "mac" / "install.sh").read_text("utf-8").replace("\r\n", "\n")
        undo = text[text.index("installed=0 changed=0"):text.index("trap 'exit 143'")]
        turns = text[text.index("# One installer at a time"):text.index('[ -f "$INSTALL_DIR/jcc/__init__.py" ] && upgrade=1\n')]
        made = folder / "turns.sh"
        made.write_text(f'set -eu\nsay() {{ printf "%s\\n" "$*"; }}\nPROGRESS=0 QUIET=1 work="$(mktemp -d)" INSTALL_DIR="{there}/app" SOURCE="{there}/new"\n{undo}\n{turns}\n'
                        'say WORKING; sleep 4\n[ "$1" != fails ] || exit 1\ncp "$SOURCE/VERSION" "$INSTALL_DIR/VERSION"\ninstalled=1\nexit 0\n', "utf-8")
        return ["bash", str(made)]

    def two(self, first: str) -> list[tuple[int, str]]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            for name, version in (("app", "1.0.0"), ("new", "1.0.1")):
                (folder / name).mkdir()
                (folder / name / "VERSION").write_text(version + "\n", "utf-8")
            argv, env = self.script(folder), {**os.environ, "TMPDIR": str(folder), "TEMP": str(folder)}
            begun = [subprocess.Popen([*argv, first], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)]
            for line in begun[0].stdout:
                if "WORKING" in line:
                    break
            begun.append(subprocess.Popen([*argv, "works"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env))
            said = [each.communicate(timeout=60)[0] for each in begun]
            self.assertEqual((folder / "app" / "VERSION").read_text("utf-8").strip(), "1.0.1")
            return [(each.returncode, text) for each, text in zip(begun, said)]

    def test_the_second_waits_and_leaves_what_the_first_put_in_place(self):
        (first, _), (second, said) = self.two("works")
        self.assertEqual((first, second), (0, 0), said)
        self.assertIn("nothing left to do", said)
        self.assertNotIn("WORKING", said)

    def test_the_second_does_the_work_when_the_first_failed(self):
        (first, _), (second, said) = self.two("fails")
        self.assertEqual((first, second), (1, 0), said)
        self.assertIn("WORKING", said)


class TheVersionLine(unittest.TestCase):
    """VERSION is one line. A checkout on Windows can end it in a carriage return, which must not reach a Mac's Info.plist."""

    def test_the_file_has_a_plain_line_ending_on_every_computer(self):
        self.assertIn("VERSION text eol=lf", (REPO / ".gitattributes").read_text("utf-8").splitlines())

    @unittest.skipIf(os.name == "nt" or not shutil.which("bash"), "needs bash")
    def test_the_mac_scripts_read_it_without_its_line_ending(self):
        for script, begins, place in (("build_helper.sh", 'version="$(', "here"), ("install.sh", '  version="$(', "INSTALL_DIR")):
            line = next(line for line in (REPO / "installer" / "mac" / script).read_text("utf-8").splitlines() if line.startswith(begins))
            for ending in ("\n", "\r\n", "\r", ""):
                with self.subTest(script=script, ending=ending), tempfile.TemporaryDirectory() as folder:
                    here = Path(folder) / "installer" / "mac" if place == "here" else Path(folder)
                    here.mkdir(parents=True, exist_ok=True)
                    (Path(folder) / "VERSION").write_bytes(b"9.8.7" + ending.encode())
                    said = subprocess.run(["bash", "-c", f'set -euo pipefail; {place}="$1"; {line.strip()}\nprintf "<%s>" "$version"', "x", str(here)], capture_output=True, text=True, timeout=30)
                    self.assertEqual((said.stdout, said.returncode), ("<9.8.7>", 0), said.stderr)
            if script == "install.sh":
                said = subprocess.run(["bash", "-c", f'set -euo pipefail; INSTALL_DIR=/nowhere; {line.strip()}\nprintf "<%s>" "$version"'], capture_output=True, text=True, timeout=30)
                self.assertEqual(said.stdout, "<0.0.0>", "no such file")

    def test_every_line_of_the_mac_scripts_that_reads_it_drops_the_carriage_return(self):
        for script in ("build_helper.sh", "install.sh"):
            for line in (REPO / "installer" / "mac" / script).read_text("utf-8").splitlines():
                reads = line.count('/VERSION"') - line.count('runtime/VERSION"') - line.count('[ -f "$INSTALL_DIR/VERSION" ]')
                self.assertEqual(line.count("tr -d '\\r'"), reads, line)


class Packages(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jarvis-packages-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_windows_zip_has_the_app_and_its_installer_and_nothing_private_or_internal(self):
        windows = load("installer/windows/build.py", "jarvis_windows_build")
        if os.name != "nt":                           # (JARVIS.exe gets its icon and name from Windows itself, so the real one is only made there)
            stand_in = self.tmp / "desktop.tar.xz"
            stand_in.write_bytes(b"stand-in")
            stood_in = mock.patch.object(windows.desktop_runtime, "pack", lambda which: stand_in)
            stood_in.start()
            self.addCleanup(stood_in.stop)
        names = zipfile.ZipFile(windows.build_zip(self.tmp)).namelist()
        for wanted in ("install.ps1", "uninstall.ps1", "jcc/__init__.py", "jcc/firstrun.py", "config/default.toml", "VERSION"):
            self.assertIn(wanted, names)
        for name in names:
            self.assertFalse(name.startswith(LEFT_OUT), name)
        for unwanted in ("LEDGER.md", "scripts/deploy.py", "config/local.toml", ".python"):
            self.assertNotIn(unwanted, names)

    def test_the_mac_zip_has_its_scripts_executable_with_unix_line_endings(self):
        mac = load("installer/mac/build.py", "jarvis_mac_build")
        target = mac.build_zip(self.tmp)
        with zipfile.ZipFile(target) as z:
            infos = {i.filename: i for i in z.infolist()}
            for name in (".jarvis-app/install.sh", ".jarvis-app/uninstall.sh", "Install JARVIS.command"):
                info = infos[f"JARVIS Installer/{name}"]
                self.assertEqual(info.create_system, 3)
                self.assertTrue((info.external_attr >> 16) & stat.S_IXUSR, name)
                self.assertNotIn(b"\r", z.read(info))
            plain = infos["JARVIS Installer/.jarvis-app/jcc/__init__.py"]
            self.assertFalse((plain.external_attr >> 16) & stat.S_IXUSR)
            self.assertFalse(any(n.startswith("JARVIS Installer/.jarvis-app/" + p) for n in infos for p in LEFT_OUT))
            shown = sorted({n.split("/")[1] for n in infos if n.count("/") >= 1})
            self.assertEqual(shown, [".jarvis-app", "Install JARVIS.command", "Read me first.txt"],
                             "opened, the package shows the installer and a note; the app's files are tucked away")
            note = z.read("JARVIS Installer/Read me first.txt").decode("utf-8")
            self.assertIn("Open Anyway", note, "it says what to do when macOS blocks the installer")

    def test_the_version_is_one_plain_version(self):
        payload = load("installer/payload.py", "jarvis_payload")
        self.assertRegex(payload.version(), r"^\d+\.\d+\.\d+$")

    def test_a_mac_stage_folder_keeps_the_executable_bits(self):
        if sys.platform == "win32":
            self.skipTest("Windows does not keep Unix permissions on files")
        mac = load("installer/mac/build.py", "jarvis_mac_build_stage")
        folder = mac.stage(self.tmp / "stage")
        self.assertTrue((folder / ".jarvis-app" / "install.sh").stat().st_mode & stat.S_IXUSR)
        self.assertTrue((folder / "Install JARVIS.command").stat().st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
