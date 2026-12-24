"""Build the Windows packages: dist/JARVIS-windows.zip and dist/JARVIS-Setup.exe.

    python installer/windows/build.py [--out FOLDER]

The zip holds the app's files (exactly those git lists, less tests, installers, website, CI, the ledger and the
owner's deployment tool) with install.ps1 and uninstall.ps1 at the top, for people who prefer to unpack it and run
install.ps1 themselves.

JARVIS-Setup.exe is the same zip inside a small program (setup.cs) that shows a window while it unpacks it and runs its
install.ps1. It is compiled with the C# compiler every Windows has, so nothing is downloaded to build it, and it is not
signed (see docs/INSTALL.md). The zip can be built anywhere and the Setup.exe only on Windows.
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from payload import REPO, app_files, fits, version  # noqa: E402
import desktop_runtime  # noqa: E402  (installer/desktop_runtime.py: the program that shows its window)
import runtime  # noqa: E402  (installer/runtime.py: the Python the package carries)

INSTALLER_FILES = ("install.ps1", "uninstall.ps1")


def crlf(path: Path) -> bytes:
    """Windows scripts with Windows line endings, whatever the checkout did to them: cmd.exe misreads labels without."""
    return path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")


def build_zip(out: Path, repo: Path = REPO, with_python: bool = True) -> Path:
    """dist/JARVIS-windows.zip: the app's files plus install.ps1 and uninstall.ps1 at the top."""
    out.mkdir(parents=True, exist_ok=True)
    target = out / "JARVIS-windows.zip"
    names = app_files(repo)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name in names:
            z.write(repo / name, name)
        for name in INSTALLER_FILES:
            z.writestr(name, crlf(HERE / name))
        if with_python:
            # JARVIS's own Python, as one inner zip that the installer unpacks in one go (see installer/runtime.py).
            import io
            inner = io.BytesIO()
            with zipfile.ZipFile(inner, "w", zipfile.ZIP_DEFLATED) as rt:
                runtime.add_to_zip(rt, runtime.fetch("windows"), "")
            z.writestr("runtime/python.zip", inner.getvalue(), compress_type=zipfile.ZIP_STORED)
            z.writestr("runtime/VERSION", runtime.VERSION + "+" + runtime.RELEASE + "\n")
            z.write(desktop_runtime.pack("windows"), "runtime/desktop.pack", compress_type=zipfile.ZIP_STORED)
            z.write(HERE.parent / "unpack.py", "runtime/unpack.py")
            sys.path.insert(0, str(REPO))
            from jcc.tray import icon_bytes
            z.writestr("runtime/jarvis.ico", icon_bytes(48))              # (drawing it on each computer took seconds)
            z.writestr("runtime/DESKTOP", desktop_runtime.marker() + "\n")
    fits(target)
    return target


def compiler() -> Path:
    """The C# compiler that is part of every Windows 10 and 11 (.NET Framework 4)."""
    found = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    if not found.is_file():
        raise SystemExit("The C# compiler of the .NET Framework was not found; JARVIS-Setup.exe can only be built on Windows.")
    return found


def build_setup(out: Path, zip_path: Path, repo: Path = REPO) -> Path:
    """dist/JARVIS-Setup.exe: setup.cs, with the package and the hologram inside it."""
    csc = compiler()
    target = (out / "JARVIS-Setup.exe").resolve()
    target.unlink(missing_ok=True)
    sys.path.insert(0, str(REPO))
    from jcc.icon import ico
    with tempfile.TemporaryDirectory(prefix="jarvis-setup-") as work:
        stage = Path(work)
        pictures = desktop_runtime._icons(ico)
        head, at = struct.pack("<HHH", 0, 1, len(pictures)), 6 + 16 * len(pictures)
        for size, data in pictures:
            head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), at)
            at += len(data)
        (stage / "jarvis.ico").write_bytes(head + b"".join(data for _, data in pictures))
        now = version(repo)
        (stage / "about.cs").write_text("".join(f'[assembly: System.Reflection.{what}("{text}")]\n' for what, text in (
            ("AssemblyTitle", "JARVIS Setup"), ("AssemblyProduct", "JARVIS"), ("AssemblyCompany", "JARVIS (open source)"),
            ("AssemblyVersion", now + ".0"), ("AssemblyInformationalVersion", now))), "utf-8")
        wpf = csc.parent / "WPF"
        done = subprocess.run([str(csc), "/nologo", "/optimize+", "/target:winexe", "/platform:anycpu", f"/out:{target}",
                               f"/win32icon:{stage / 'jarvis.ico'}", f"/win32manifest:{HERE / 'setup.manifest'}",
                               f"/resource:{zip_path},package.zip", f"/resource:{HERE.parent / 'hologram.png'},hologram.png",
                               *(f"/reference:{wpf / name}.dll" for name in ("PresentationFramework", "PresentationCore", "WindowsBase", "UIAutomationTypes", "UIAutomationProvider")),
                               *(f"/reference:{name}.dll" for name in ("System", "System.Core", "System.Xaml", "System.IO.Compression")),
                               str(HERE / "setup.cs"), str(stage / "about.cs")], capture_output=True, text=True, errors="replace")
    if done.returncode or not target.is_file():
        raise SystemExit("JARVIS-Setup.exe could not be compiled:\n" + done.stdout + done.stderr)
    fits(target)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the JARVIS Windows packages.")
    parser.add_argument("--out", default=str(REPO / "dist"), help="where to put the packages (default: dist)")
    parser.add_argument("--zip-only", action="store_true", help="make only the zip (works on any system)")
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    zip_path = build_zip(out)
    print(f"Made {zip_path} (version {version()})")
    if not args.zip_only:
        print(f"Made {build_setup(out, zip_path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
