"""The program that shows JARVIS's window (Electron), made ready for the packages.

The official builds of one Electron release, pinned by name and checked against their published SHA-256 before they are
used, as with the Python JARVIS carries (runtime.py). Each is given JARVIS's name and icon, has the parts nobody uses
left out, and is packed small. It holds only a few lines that read JARVIS's window code from the installed app
(jcc/window), so an update of JARVIS that keeps this release does not have to touch the program itself: on a Mac what
its owner allowed it (microphone, Accessibility) then stays allowed.

    python installer/desktop_runtime.py --here      unpack it into this working copy, to try the window from source
"""
from __future__ import annotations

import hashlib
import io
import json
import lzma
import os
import plistlib
import re
import shutil
import struct
import sys
import tempfile
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import unpack  # noqa: E402  (installer/unpack.py: how it is unpacked again, on the computer it is installed on)

REPO = Path(__file__).resolve().parents[1]
CACHE = REPO / "dist" / "runtime-cache"
VERSION = "45.8.2"
BASE = f"https://github.com/electron/electron/releases/download/v{VERSION}/"
BUILDS = {   # name in the packages -> (archive, its SHA-256 as published in the release's SHASUMS256.txt)
    "windows": (f"electron-v{VERSION}-win32-x64.zip", "995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3"),
    "mac-arm64": (f"electron-v{VERSION}-darwin-arm64.zip", "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e"),
    "mac-x86_64": (f"electron-v{VERSION}-darwin-x64.zip", "5f24b6b10fdc4c40ca1ff4927cc4f7f29a3743f63230a4970d10c282f5b8ab2f"),
}
# Raised when anything in the finished program changes (its icon and its texts for macOS too): an update leaves the
# program that is there alone when this says the same. tests/test_installers.py notices when it was forgotten.
RECIPE = 3
STUB = """'use strict';
// JARVIS's window code is part of the installed app, not of this program (see installer/desktop_runtime.py).
const fs = require('fs'), path = require('path');
let root = '';
try { root = fs.readFileSync(path.join(process.resourcesPath, 'install-dir'), 'utf8').trim(); } catch {}
root = root || path.resolve(process.resourcesPath, '..', '..', '..');
const read = file => { try { return fs.readFileSync(path.join(root, file), 'utf8'); } catch { return ''; } };
const code = path.join(root, 'jcc', 'window', 'main.js');
if (fs.existsSync(code)) require(code);
else {
  const { app, dialog } = require('electron');
  // A JARVIS from before it had a window of its own (an update that failed was taken back): it is started the way it
  // starts itself, and opens in a browser's window. (One that has "--service" would only come back here.)
  const old = read('jcc/desktop.py'), python = read('.python').split(/\\r?\\n/)[0].trim();
  const failed = () => {
    dialog.showErrorBox('JARVIS could not start', 'Its files were not found. Run the JARVIS installer again.');
    app.exit(1);
  };
  if (!old || old.includes('--service') || !python) failed();
  else {
    const child = require('child_process').spawn(python, ['-m', 'jcc.desktop', ...process.argv.filter(a => a === '--background' || a === '--listen')],
      { cwd: root, env: { ...process.env, PYTHONPATH: root }, detached: true, stdio: 'ignore', windowsHide: true });
    child.once('error', failed);
    child.once('spawn', () => { child.unref(); app.exit(0); });
  }
}
"""
USES = {
    "NSCameraUsageDescription": "JARVIS shows your camera in a panel when you ask for it.",
    "NSMicrophoneUsageDescription": "JARVIS listens when you talk to it, dictate or say its name.",
    "NSAppleEventsUsageDescription": "JARVIS opens and works in other apps when you ask it to.",
    "NSDocumentsFolderUsageDescription": "JARVIS keeps its memory as notes in a folder you chose, and reads and writes them there.",
    "NSDesktopFolderUsageDescription": "JARVIS opens and reads files on your Desktop when you ask it to.",
    "NSDownloadsFolderUsageDescription": "JARVIS opens and reads files in Downloads when you ask it to.",
}
# Doors into the program from outside that JARVIS never uses, closed for good ("fuses", at fixed places in it): running
# it as plain Node, options for Node from the environment, and Node's debugger from the command line.
SENTINEL, CLOSED = b"dL7pKGdnNz796PbbjQWNKmHXBZaB9tsX", (0, 2, 3)


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def fetch(which: str, cache: Path = CACHE) -> Path:
    """One build's archive, from the cache or downloaded, and always checked against its SHA-256."""
    name, sha = BUILDS[which]
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / name
    if target.is_file() and _sha(target) == sha:
        return target
    part = target.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "JARVIS-build"}), timeout=300) as answer, part.open("wb") as out:
        shutil.copyfileobj(answer, out, 1 << 20)
    got = _sha(part)
    if got != sha:
        part.unlink(missing_ok=True)
        raise SystemExit(f"The Electron download {name} does not match its published fingerprint ({got} is not {sha}).")
    os.replace(part, target)
    return target


def close_doors(program: bytes) -> bytes:
    """The program with those fuses off. Every place that has them is changed (a program for two chips has two)."""
    found, at = bytearray(program), 0
    changed = 0
    while (at := program.find(SENTINEL, at)) >= 0:
        first = at + len(SENTINEL) + 2                      # after the sentinel: the fuses' own version, and how many there are
        if program[first - 2] != 1 or program[first - 1] <= max(CLOSED):
            raise SystemExit("This Electron's fuses are laid out differently: look at electron/fuses before using it.")
        for number in CLOSED:
            if found[first + number] in b"01":
                found[first + number] = ord("0")
        changed += 1
        at = first
    if not changed:
        raise SystemExit("This Electron's fuses were not found.")
    return bytes(found)


def _dress_windows(exe: Path, version: str) -> None:
    """JARVIS's icon and name in the program file (what the taskbar, Task Manager and Windows' own lists show)."""
    if os.name != "nt":
        raise SystemExit("The Windows program can only be made on Windows.")
    import ctypes
    from ctypes import wintypes
    sys.path.insert(0, str(REPO))
    from jcc.icon import ico
    data = _icons(ico)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.BeginUpdateResourceW.restype = wintypes.HANDLE
    kernel.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    kernel.UpdateResourceW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    kernel.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    handle = kernel.BeginUpdateResourceW(str(exe), False)
    if not handle:
        raise SystemExit(f"The program's icon could not be changed (error {ctypes.get_last_error()}).")
    keep = []

    def put(kind: int, name: int, blob: bytes) -> None:
        buffer = ctypes.create_string_buffer(blob, len(blob))
        keep.append(buffer)
        if not kernel.UpdateResourceW(handle, kind, name, 1033, buffer, len(blob)):
            raise SystemExit(f"The program's icon could not be changed (error {ctypes.get_last_error()}).")
    group = struct.pack("<HHH", 0, 1, len(data))
    for number, (size, blob) in enumerate(data, 1):
        put(3, 100 + number, blob)                                                           # RT_ICON
        group += struct.pack("<BBBBHHIH", size % 256, size % 256, 0, 0, 1, 32, len(blob), 100 + number)
    put(14, 1, group)                                                                        # RT_GROUP_ICON, the one Electron's own icon has
    put(16, 1, _version_info(version))                                                       # RT_VERSION
    if not kernel.EndUpdateResourceW(handle, False):
        raise SystemExit(f"The program's icon could not be changed (error {ctypes.get_last_error()}).")


def _icons(ico) -> list[tuple[int, bytes]]:
    """(size, picture) for each size a Windows icon needs, out of the .ico files JARVIS draws."""
    found = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        data = ico(size)
        length, start = struct.unpack_from("<II", data, 6 + 8)
        found.append((size, data[start:start + length]))
    return found


def _version_info(version: str) -> bytes:
    """A VS_VERSIONINFO block: the names and the version Windows shows for the file."""
    numbers = ([int(part) for part in re.findall(r"\d+", version)] + [0, 0, 0, 0])[:4]

    def block(key: str, value: bytes = b"", inside: bytes = b"", text: bool = False, count: int | None = None) -> bytes:
        head = key.encode("utf-16-le") + b"\0\0"
        head += b"\0" * (-(6 + len(head)) % 4)
        body = value + b"\0" * (-len(value) % 4 if inside else 0) + inside
        whole = struct.pack("<HHH", 6 + len(head) + len(body), len(value) // 2 if text else len(value) if count is None else count, 1 if text else 0) + head + body
        return whole

    def joined(parts: list[bytes]) -> bytes:
        out = b""
        for part in parts:
            out += b"\0" * (-len(out) % 4) + part
        return out
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, numbers[0] << 16 | numbers[1], numbers[2] << 16 | numbers[3],
                        numbers[0] << 16 | numbers[1], numbers[2] << 16 | numbers[3], 0x3F, 0, 0x40004, 1, 0, 0, 0)
    words = {"CompanyName": "JARVIS (open source)", "FileDescription": "JARVIS", "FileVersion": version, "InternalName": "JARVIS",
             "OriginalFilename": "JARVIS.exe", "ProductName": "JARVIS", "ProductVersion": version, "LegalCopyright": "Electron and Chromium: see LICENSES.chromium.html"}
    strings = joined([block(key, (value + "\0").encode("utf-16-le"), text=True) for key, value in words.items()])
    table = block("StringFileInfo", inside=block("040904b0", inside=strings))
    names = block("VarFileInfo", inside=block("Translation", struct.pack("<HH", 0x409, 1200)))
    return block("VS_VERSION_INFO", fixed, joined([table, names]))


def marker() -> str:
    """Which program this is: an installed one that says the same is left as it is."""
    return f"electron {VERSION} r{RECIPE}"


def _app() -> dict[str, bytes]:
    return {"app/package.json": json.dumps({"name": "jarvis", "productName": "JARVIS", "version": VERSION, "main": "main.js"}, indent=1).encode(),
            "app/main.js": STUB.encode(), "jarvis-desktop": (marker() + "\n").encode()}


def _icns() -> bytes:
    """JARVIS's icon as a Mac keeps it: one PNG picture for each size."""
    sys.path.insert(0, str(REPO))
    from jcc.icon import png
    parts = b"".join(kind + struct.pack(">I", 8 + len(data)) + data for kind, data in
                     ((kind, png(size)) for kind, size in ((b"ic11", 32), (b"ic12", 64), (b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024))))
    return b"icns" + struct.pack(">I", 8 + len(parts)) + parts


def files(which: str, cache: Path = CACHE):
    """Every file of the finished program: (its name, its content, its permissions, where it points if it is a link).
    On Windows the files of a folder; on a Mac those of JARVIS.app."""
    archive, mac = zipfile.ZipFile(fetch(which, cache)), which != "windows"
    top, bundle, closed = "Electron.app/Contents/", "JARVIS.app/Contents/", 0
    for item in archive.infolist():
        name, mode = item.filename, item.external_attr >> 16
        if ".." in name.split("/") or name.startswith("/"):
            raise SystemExit(f"{name}: not a name this build may hold.")
        if item.is_dir() or name == "version" or name.endswith("default_app.asar"):
            continue
        data, link = archive.read(item), ""
        if mac:
            if name in ("LICENSE", "LICENSES.chromium.html"):
                name = bundle + "Resources/" + name
            elif not name.startswith(top) or name == top + "Resources/electron.icns" or ".lproj/" in name and "/en.lproj/" not in name:
                continue                                     # (JARVIS speaks English: the other languages' texts are left out)
            else:
                name = bundle + name[len(top):]
                name = bundle + "MacOS/JARVIS" if name == bundle + "MacOS/Electron" else name
            if mode & 0o170000 == 0o120000:
                data, link = b"", data.decode()
            elif name == bundle + "Info.plist":
                data = _plist(data)
        elif name == "electron.exe":
            name = "JARVIS.exe"
        elif name.startswith("locales/") and name != "locales/en-US.pak":
            continue
        if SENTINEL in data:
            data, closed = close_doors(data), closed + 1
        if name == "JARVIS.exe":
            with tempfile.TemporaryDirectory(prefix="jarvis-desktop-") as work:
                exe = Path(work) / name
                exe.write_bytes(data)
                _dress_windows(exe, VERSION)
                data = exe.read_bytes()
        yield name, data, (mode & 0o777) or 0o644, link
    if not closed:
        raise SystemExit("This Electron's fuses were not found.")
    resources = bundle + "Resources/" if mac else "resources/"
    for name, data in _app().items():
        yield resources + name, data, 0o644, ""
    if mac:
        yield resources + "AppIcon.icns", _icns(), 0o644, ""


def _plist(data: bytes) -> bytes:
    info = plistlib.loads(data)
    info.pop("ElectronAsarIntegrity", None)
    for key in [key for key in info if key.endswith("UsageDescription")]:
        info.pop(key)                                        # (Electron's own: camera, Bluetooth. JARVIS uses neither.)
    info.update({"CFBundleName": "JARVIS", "CFBundleDisplayName": "JARVIS", "CFBundleIdentifier": "local.jarvis.desktop", "CFBundleExecutable": "JARVIS",
                 "CFBundleVersion": f"{VERSION}.{RECIPE}",     # (a Mac keeps the icon it knows for as long as this number is the same)
                 "CFBundleIconFile": "AppIcon", "NSHighResolutionCapable": True, "LSUIElement": True,   # (in the Dock only while its window is open)
                 **USES})
    return plistlib.dumps(info)


PIECES = 8          # (each is unpacked on a processor core of its own: installer/unpack.py)


def pack(which: str, cache: Path = CACHE) -> Path:
    """The finished program as one small archive that unpacks fast (kept in the cache: packing takes a minute or so)."""
    code = hashlib.sha256(BUILDS[which][1].encode() + Path(__file__).read_bytes() + (REPO / "jcc" / "icon.py").read_bytes()).hexdigest()[:16]
    target = cache / f"desktop-{which}-{code}.pack"
    if target.is_file():
        return target
    fetch(which, cache)
    listed, content = [], io.BytesIO()
    for name, data, mode, link in files(which, cache):
        listed.append((name, len(data), mode, link))
        content.write(data)
    whole = content.getbuffer()
    size = -(-len(whole) // PIECES)
    pieces = [whole[at:at + size] for at in range(0, len(whole), size)]
    with ThreadPoolExecutor(min(PIECES, os.cpu_count() or 1)) as pool:
        packed = list(pool.map(lambda piece: lzma.compress(piece, preset=6), pieces))
    part = target.with_suffix(".part")
    with part.open("wb") as out:
        out.write(unpack.FIRST)
        out.write(json.dumps({"files": listed, "pieces": [(len(p), len(w)) for p, w in zip(packed, pieces)]}).encode() + b"\n")
        out.writelines(packed)
    os.replace(part, target)
    return target


def pack_all(which: list[str], cache: Path = CACHE) -> list[Path]:
    """Several at the same time: each on a processor core of its own."""
    with ProcessPoolExecutor(len(which)) as pool:
        return list(pool.map(pack, which, [cache] * len(which)))


def main() -> int:
    if "--here" in sys.argv:
        which = "windows" if os.name == "nt" else "mac-arm64" if os.uname().machine == "arm64" else "mac-x86_64"
        target = REPO / "runtime" / "desktop"
        shutil.rmtree(target, ignore_errors=True)
        for name, data, mode, link in files(which):
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if link:
                path.symlink_to(link)
            else:
                path.write_bytes(data)
                path.chmod(mode)
        print("Unpacked in", target)
        return 0
    for which, found in zip(BUILDS, pack_all(list(BUILDS))):
        print(which, found, round(found.stat().st_size / 1e6, 1), "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
