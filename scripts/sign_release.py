"""Sign a JARVIS release, so that copies of JARVIS will install it (jcc/updates.py).

    python scripts/sign_release.py --new-key          make the signing key (once): the private half goes into this
                                                      computer's key store, and the public half is printed, to be put
                                                      into PUBLIC_KEY in jcc/updates.py
    python scripts/sign_release.py v0.1.4 --commit C  sign that release, made from the reviewed commit C (all 40
                                                      characters): waits until its packages are built, fetches them,
                                                      compares them with C, lists their fingerprints in
                                                      jarvis-update.json, signs the list (jarvis-update.sig) and adds
                                                      both files to the release
              ... --accept FINGERPRINT                confirm one part that cannot be compared (once for each)
    python scripts/sign_release.py --export-key       print the private key, for its owner to keep in a password
                                                      manager (without it no further release can be signed)

Run it in a clean copy of the code at the reviewed commit. Every file that comes from the project must be the one in that
commit, and the Python and the window program must be the ones pinned in it (they are fetched for this). What was compiled
or made on GitHub's computers is listed with its SHA-256, and nothing is signed until each is confirmed with --accept.
A disk image can be opened only on a Mac: on another computer nothing in JARVIS.dmg is compared, and the whole file is
listed to be confirmed, like JARVIS-Setup.exe.

--commit and --accept do different things. --commit is checked here: what differs from that commit is refused. --accept
checks nothing: it says that you know the fingerprint. The list is computed from GitHub's own files, so it cannot vouch
for them. A fingerprint from your own build of the same commit can; the same file built twice may still differ, and then
it does not help. Without one, confirming a part means trusting GitHub's build for it: a part changed there before
signing would be signed too.

The private key never leaves the key store except with --export-key, and is never written to a file. Someone who took
over the GitHub account could change a release's packages, but not sign them, and a package changed before it is signed
is refused here, except in a part that was confirmed. Adding the files to the release needs a GitHub sign-in with
permission to write to the repository; it is taken from git's own credential helper (or GITHUB_TOKEN), and never printed.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import lzma
import os
import plistlib
import re
import secrets as random
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jcc import ed25519, secrets, updates  # noqa: E402

KEY_NAME = "update-signing"
PACKAGES = ("JARVIS-Setup.exe", "JARVIS-windows.zip", "JARVIS-mac.zip", "JARVIS.dmg")


def private_key() -> bytes:
    text = os.environ.get("JCC_UPDATE_SIGNING_KEY") or secrets._cred_read(KEY_NAME) or ""
    try:
        seed = bytes.fromhex(text.strip())
    except ValueError:
        seed = b""
    if len(seed) != 32:
        raise SystemExit("There is no signing key on this computer. Make one with --new-key (once), or set JCC_UPDATE_SIGNING_KEY.")
    return seed


def manifest_for(version: str, files: dict[str, bytes]) -> bytes:
    """The list of a release's packages and their fingerprints, as the exact bytes that are signed."""
    listed = {name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)} for name, data in sorted(files.items())}
    body = {"app": "JARVIS", "version": version, "tag": "v" + version, "signed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "files": listed}
    return json.dumps(body, indent=1, sort_keys=True).encode("utf-8")


def sign(seed: bytes, body: bytes) -> bytes:
    """The signature file's content: the signature in hex. Checked against the key built into JARVIS before it is used."""
    signature = ed25519.sign(seed, body)
    if not ed25519.verify(updates.PUBLIC_KEY, body, signature):
        raise SystemExit("This computer's signing key is not the one built into JARVIS (PUBLIC_KEY in jcc/updates.py). Nothing was signed.")
    return signature.hex().encode("ascii")


# --------------------------------------------------------------------------------------------------------- GitHub
def token() -> str:
    if os.environ.get("GITHUB_TOKEN"):
        return os.environ["GITHUB_TOKEN"]
    done = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", capture_output=True, text=True,
                          env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}, timeout=60)
    found = next((line[9:] for line in done.stdout.splitlines() if line.startswith("password=")), "")
    if not found:
        raise SystemExit("No GitHub sign-in was found (git credential fill, or GITHUB_TOKEN).")
    return found


def call(method: str, url: str, data: bytes | None = None, kind: str = "application/json", auth: str = "") -> tuple[int, bytes]:
    headers = {"User-Agent": "JARVIS-release-signer", "Accept": "application/vnd.github+json"}
    if auth:
        headers["Authorization"] = "Bearer " + auth
    if data is not None:
        headers["Content-Type"] = kind
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=300) as answer:
            return answer.status, answer.read()
    except urllib.error.HTTPError as problem:
        return problem.code, problem.read()


def tag_commit(api: str, tag: str, auth: str) -> str:
    """The commit a tag points to on GitHub ("" when there is none)."""
    status, raw = call("GET", f"{api}/git/ref/tags/{tag}", auth=auth)
    found = json.loads(raw).get("object", {}) if status == 200 else {}
    if found.get("type") == "tag":                          # (a tag with a message of its own: the commit is one step further)
        status, raw = call("GET", f"{api}/git/tags/{found['sha']}", auth=auth)
        found = json.loads(raw).get("object", {}) if status == 200 else {}
    return found.get("sha", "") if found.get("type") == "commit" else ""


# ------------------------------------------------------------------------------------------------ the reviewed code
def git(*args: str) -> bytes:
    done = subprocess.run(["git", "-C", str(ROOT), "--no-replace-objects", *args], capture_output=True, timeout=300)
    if done.returncode:
        raise SystemExit(f"git {' '.join(args[:3])} failed: {done.stderr.decode('utf-8', 'replace').strip()[:400]}")
    return done.stdout


def reviewed(commit: str, tag: str, version: str) -> list[dict[str, bytes]]:
    """The files of the reviewed commit, by name: as they are in it, and as git writes them on Windows (line endings)."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise SystemExit("Name the commit you reviewed, all 40 characters of it: --commit. Nothing was signed.")
    if git("rev-parse", "HEAD").decode().strip() != commit:
        raise SystemExit("This copy of the code is not at that commit. Nothing was signed.")
    if git("status", "--porcelain", "--untracked-files=all").strip():
        raise SystemExit("This copy of the code has changes that are not in the commit. Nothing was signed.")
    here = git("for-each-ref", "--format=%(objectname) %(*objectname)", f"refs/tags/{tag}").decode().split()
    if here and commit not in here:
        raise SystemExit(f"The tag {tag} in this copy does not point to that commit. Nothing was signed.")
    found = []
    for crlf, ending in (("false", "lf"), ("true", "crlf")):
        raw = git("-c", f"core.autocrlf={crlf}", "-c", f"core.eol={ending}", "archive", "--format=tar", commit)
        with tarfile.open(fileobj=io.BytesIO(raw)) as tar:
            found.append({member.name: tar.extractfile(member).read() for member in tar if member.isreg()})
    says = found[0].get("VERSION", b"").decode("utf-8").strip()
    if says != version:
        raise SystemExit(f"VERSION in that commit says {says}, not {version}. Nothing was signed.")
    return found


def builders() -> list:
    """The scripts that make the Windows and the Mac packages: they say what belongs in one, and what is pinned."""
    found = []
    for system in ("windows", "mac"):
        spec = importlib.util.spec_from_file_location(f"jarvis_{system}_packages", ROOT / "installer" / system / "build.py")
        found.append(importlib.util.module_from_spec(spec))
        spec.loader.exec_module(found[-1])
    return found


# ---------------------------------------------------------------------------------------------- opening the packages
def unzip(data: bytes) -> dict[str, tuple[bytes, int]]:
    """A zip's files: name -> (content, Unix mode). Only a zip as Python writes it, with nothing before, between or after
    its files and each named the same in both places: every program that unpacks it then finds the same files."""
    files, at, listing = {}, 0, 0
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in sorted(z.infolist(), key=lambda one: one.header_offset):
            mark, _, flags, method, _, _, crc, packed, size, name_length, extra = struct.unpack("<4s5H3I2H", data[at:at + 30])
            name = data[at + 30:at + 30 + name_length].decode("utf-8" if flags & 0x800 else "ascii")
            if (info.header_offset != at or mark != b"PK\3\4" or flags & ~0x800 or extra or info.extra or info.comment
                    or (flags, method, crc, packed, size) != (info.flag_bits, info.compress_type, info.CRC, info.compress_size, info.file_size)
                    or not name == info.filename == info.orig_filename or "\\" in name or name.endswith("/") or name in files):
                raise ValueError(f"the zip is laid out in an unusual way at {info.filename!r}")
            files[name] = z.read(info), info.external_attr >> 16
            at += 30 + name_length + packed
            listing += 46 + name_length
        if at != z.start_dir or len(data) != at + listing + 22:
            raise ValueError("the zip holds something besides its files")
    return files


def unpack(data: bytes, first: bytes) -> dict[str, tuple[bytes, int, str]]:
    """The files of a window program's archive (installer/unpack.py): name -> (content, mode, where a link points)."""
    if not data.startswith(first):
        raise ValueError("this is not a JARVIS archive")
    listing, rest = data[len(first):].split(b"\n", 1)
    listed, pieces, at = json.loads(listing), [], 0
    for packed, size in listed["pieces"]:
        reader = lzma.LZMADecompressor()
        pieces.append(reader.decompress(rest[at:at + packed]))
        if packed < 0 or not reader.eof or reader.unused_data or len(pieces[-1]) != size:
            raise ValueError("the archive is not complete")
        at += packed
    whole, files, start = b"".join(pieces), {}, 0
    for name, size, mode, link in listed["files"]:
        if name in files or size < 0 or link and size:
            raise ValueError(f"{name}: not a file this archive may hold")
        files[name] = whole[start:start + size], mode, link
        start += size
    if at != len(rest) or start != len(whole):
        raise ValueError("the archive is not complete, or holds something more")
    return files


class NeedsMac(ValueError):
    """This computer has no way to open a disk image."""


def dmg_files(data: bytes) -> dict[str, tuple[bytes, int]]:
    """A disk image's files: name -> (content, Unix mode). It is opened to be read only, and closed again."""
    if sys.platform != "darwin":
        raise NeedsMac("a disk image can be opened only on a Mac")
    with tempfile.TemporaryDirectory(prefix="jarvis-dmg-", ignore_cleanup_errors=True) as work:
        image = Path(work) / "JARVIS.dmg"
        image.write_bytes(data)
        done = subprocess.run(["hdiutil", "attach", "-readonly", "-nobrowse", "-noautoopen", "-mountrandom", work, "-plist", str(image)],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
        if done.returncode:
            raise ValueError("the disk image could not be opened")
        volumes = [place["mount-point"] for place in plistlib.loads(done.stdout)["system-entities"] if place.get("mount-point")]
        try:
            if len(volumes) != 1:
                raise ValueError("the disk image does not hold exactly one volume")
            return _folder(Path(volumes[0]))
        finally:
            for volume in volumes:
                subprocess.run(["hdiutil", "detach", "-force", volume], capture_output=True, timeout=120)


def _folder(top: Path) -> dict[str, tuple[bytes, int]]:
    def stop(problem: OSError):
        raise problem
    files = {}
    for folder, folders, names in os.walk(top, onerror=stop):
        for path in (Path(folder) / name for name in [*folders, *names]):
            mode, name = path.lstat().st_mode, unicodedata.normalize("NFC", path.relative_to(top).as_posix())
            if stat.S_ISREG(mode):
                files[name] = path.read_bytes(), mode
            elif not stat.S_ISDIR(mode):
                raise ValueError(f"{name} is a link; the package can carry files only")
    return files


def macos_note(name: str, data: bytes, mode: int) -> bool:
    """Whether a file is one macOS itself writes into a disk image and nobody runs: how Finder shows the window, and the
    disk's own log. Its name, its content and its permissions all have to be those of such a file."""
    if mode & 0o111:
        return False
    if name == ".DS_Store":
        return data.startswith(b"\0\0\0\1Bud1")
    if name == ".fseventsd/fseventsd-uuid":
        return bool(re.fullmatch(rb"[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\n?", data))
    return bool(re.fullmatch(r"\.fseventsd/[0-9a-f]{16}", name)) and data.startswith(b"\x1f\x8b")


# ----------------------------------------------------------------------------- comparing them with the reviewed code
class Check:
    """What the packages hold, compared with the reviewed commit. `wrong`: what does not match. `unsure`: what nothing in
    the commit can vouch for, as (where, size, fingerprint), unless its fingerprint is among the accepted ones."""

    def __init__(self, trees: list[dict[str, bytes]], version: str, accepted: set[str]):
        (self.plain, self.windows_text), self.version, self.accepted = trees, version, accepted
        self.windows, self.mac = builders()
        self.runtime, self.desktop = self.windows.runtime, self.windows.desktop_runtime
        self.names = self.windows.app_files(ROOT)
        self.wrong, self.unsure = [], []

    def all(self, files: dict[str, bytes]) -> None:
        for name, look in (("JARVIS-windows.zip", self.windows_zip), ("JARVIS-Setup.exe", self.setup), ("JARVIS-mac.zip", self.mac_zip), ("JARVIS.dmg", self.dmg)):
            print(f"comparing {name} with the commit...", flush=True)
            try:
                look(name, files)
            except (Exception, SystemExit) as problem:              # (whatever keeps it from being read: it is not signed)
                self.wrong.append(f"{name} could not be checked: {problem}")

    def confirm(self, where: str, data: bytes) -> None:
        sha = hashlib.sha256(data).hexdigest()
        if sha not in self.accepted:
            self.unsure.append((where, len(data), sha))

    def compare(self, package: str, files: dict[str, tuple[bytes, int]], wanted: dict) -> None:
        """Exactly these files, each with one of the contents it may have, or looked at by a function of its own."""
        self.wrong += [f"{package}: {name} is missing" for name in sorted(wanted.keys() - files.keys())]
        for name, (data, mode) in sorted(files.items()):
            where, rule = f"{package}: {name}", wanted.get(name)
            if rule is None or stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                self.wrong.append(f"{where} does not belong there")
            elif callable(rule):
                rule(where, data)
            elif data not in rule:
                self.wrong.append(f"{where} is not the one in the commit")

    # ---- what is pinned in the commit
    def python_zip(self, where: str, data: bytes) -> None:
        made = io.BytesIO()
        with zipfile.ZipFile(made, "w") as z:
            self.runtime.add_to_zip(z, self.runtime.fetch("windows"), "")
        if unzip(data) != unzip(made.getvalue()):
            self.wrong.append(f"{where} is not the Python pinned in the commit")

    def python_tar(self, which: str):
        def look(where: str, data: bytes) -> None:
            if data != self.runtime.fetch(which).read_bytes():
                self.wrong.append(f"{where} is not the Python pinned in the commit")
        return look

    def program(self, which: str):
        """The window program, made here from the pinned one. Its icon is drawn into it, and JARVIS.exe finished by
        Windows itself, so those two can come out differently on another computer: then they have to be confirmed."""
        def look(where: str, data: bytes) -> None:
            if which == "windows" and os.name != "nt":
                self.desktop._dress_windows = lambda exe, version: None
            files, names = unpack(data, self.desktop.unpack.FIRST), set()
            for name, content, mode, link in self.desktop.files(which):
                names.add(name)
                found = files.get(name)
                if found == (content, mode, link):
                    continue
                if found and found[1:] == (mode, link) and name in ("JARVIS.exe", "JARVIS.app/Contents/Resources/AppIcon.icns"):
                    self.confirm(f"{where}: {name}", found[0])
                else:
                    self.wrong.append(f"{where}: {name} is not the one pinned in the commit")
            self.wrong += [f"{where}: {name} does not belong there" for name in sorted(files.keys() - names)]
        return look

    def markers(self) -> dict:
        return {"runtime/VERSION": ((self.runtime.VERSION + "+" + self.runtime.RELEASE + "\n").encode(),), "runtime/DESKTOP": ((self.desktop.marker() + "\n").encode(),)}

    # ---- the four packages
    def windows_zip(self, package: str, files: dict[str, bytes]) -> None:
        from jcc.tray import icon_bytes
        either = lambda name: (self.plain[name], self.windows_text[name])  # noqa: E731
        icon = icon_bytes(48)
        wanted = {name: either(name) for name in self.names}
        wanted.update({name: (self.plain["installer/windows/" + name].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"),) for name in self.windows.INSTALLER_FILES})
        wanted.update({"runtime/python.zip": self.python_zip, "runtime/desktop.pack": self.program("windows"), "runtime/unpack.py": either("installer/unpack.py"),
                       "runtime/jarvis.ico": lambda where, data: None if data == icon else self.confirm(where, data), **self.markers()})
        self.compare(package, unzip(files[package]), wanted)

    def setup(self, package: str, files: dict[str, bytes]) -> None:
        data = files[package]
        for what, part in (("JARVIS-windows.zip of this release", files["JARVIS-windows.zip"]), ("picture in the commit", self.plain["installer/hologram.png"])):
            if part not in data:
                self.wrong.append(f"{package} does not hold the {what}")
        self.confirm(f"{package}: its own compiled program, as the whole file", data)

    def mac_app(self) -> dict:
        """What Install JARVIS.app holds (installer/mac/build.py and build_helper.sh)."""
        mac, app = self.mac, f"{self.mac.APP_NAME}/Contents/"
        unix = lambda name: (self.plain[name].replace(b"\r\n", b"\n"),)  # noqa: E731
        inside = {name: unix(name) if mac.is_script(name) else (self.plain[name],) for name in self.names}
        inside.update({name: unix("installer/mac/" + name) for name in mac.INSTALLER_FILES})
        inside.update({placed: self.confirm for _, placed in mac.HELPERS})
        for chip in ("arm64", "x86_64"):
            inside[f"runtime/python-{chip}.tar.gz"] = self.python_tar("mac-" + chip)
            inside[f"runtime/desktop-{chip}.pack"] = self.program("mac-" + chip)
        inside.update({"runtime/unpack.py": unix("installer/unpack.py"), **self.markers()})
        about = self.plain["installer/mac/build_helper.sh"].decode("utf-8").split("<<PLIST\n", 1)[1].split("\nPLIST\n", 1)[0] + "\n"
        return {**{f"{mac.APP_NAME}/{mac.INSIDE_APP}/{name}": rule for name, rule in inside.items()},
                app + "Info.plist": (about.replace("${version}", self.version).encode("utf-8"),), app + "MacOS/Install JARVIS": self.confirm,
                app + "Resources/hologram.png": (self.plain["installer/hologram.png"],), app + "Resources/AppIcon.icns": self.confirm,
                app + "_CodeSignature/CodeResources": self.confirm}

    def mac_zip(self, package: str, files: dict[str, bytes]) -> None:
        wanted = {**self.mac_app(), self.mac.NOTE: (self.plain["installer/mac/" + self.mac.NOTE].replace(b"\r\n", b"\n"),)}
        self.compare(package, unzip(files[package]), {f"{self.mac.TOP}/{name}": rule for name, rule in wanted.items()})

    def dmg(self, package: str, files: dict[str, bytes]) -> None:
        try:
            found = dmg_files(files[package])
        except NeedsMac:
            print(f"{package} was not opened: that can be done only on a Mac. Nothing in it was compared with the commit.", flush=True)
            self.confirm(f"{package}: not opened, nothing in it was compared, as the whole file", files[package])
            return
        wanted = {**self.mac_app(), ".background/window.tiff": self.confirm, ".DS_Store": self.confirm}
        wanted.update({name: self.confirm for name in found if name.startswith(".fseventsd/")})
        wanted.update({name: (data,) for name, (data, mode) in found.items() if macos_note(name, data, mode)})
        self.compare(package, found, wanted)


def check_packages(files: dict[str, bytes], trees: list[dict[str, bytes]], version: str, accepted: set[str]) -> None:
    """Stops with everything that was found, unless the packages hold the reviewed commit and the rest is confirmed."""
    check = Check(trees, version, accepted)
    check.all(files)
    lines = []
    if check.wrong:
        lines += ["These do not match the reviewed commit:", *("  " + one for one in check.wrong[:40])]
        if len(check.wrong) > 40:
            lines.append(f"  and {len(check.wrong) - 40} more")
    if check.unsure:
        lines += ["These cannot be compared with the commit. Confirm each one you have checked with --accept and its fingerprint:",
                  *(f"  {sha}  {where} ({size} bytes)" for where, size, sha in check.unsure)]
    if lines:
        raise SystemExit("\n".join([*lines, "Nothing was signed."]))


def sign_release(tag: str, repo: str, commit: str = "", accept=(), wait_minutes: float = 30.0) -> None:
    version = tag[1:] if tag.startswith("v") else tag
    if not updates.version_tuple(version):
        raise SystemExit(f"{tag} is not a version tag such as v0.1.4.")
    trees = reviewed(commit, tag, version)
    seed = private_key()
    auth = token()
    api = f"https://api.github.com/repos/{repo}"
    if tag_commit(api, tag, auth) != commit:
        raise SystemExit(f"The tag {tag} on GitHub does not point to that commit. Nothing was signed.")
    until = time.time() + wait_minutes * 60
    while True:
        status, raw = call("GET", f"{api}/releases/tags/{tag}", auth=auth)
        release = json.loads(raw) if status == 200 else {}
        assets = {a["name"]: a for a in release.get("assets", [])}
        if all(name in assets for name in PACKAGES):
            break
        if time.time() > until:
            raise SystemExit(f"The release {tag} does not have all four packages yet: {sorted(assets)}")
        print(f"waiting for the release {tag} to be built...", flush=True)
        time.sleep(30)
    files = {}
    for name in PACKAGES:
        status, data = call("GET", assets[name]["browser_download_url"])
        if status != 200 or len(data) != assets[name]["size"]:
            raise SystemExit(f"{name} could not be fetched whole ({status}).")
        files[name] = data
        print(f"{name}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()[:16]}...", flush=True)
    check_packages(files, trees, version, {one.strip().lower() for one in accept})
    body = manifest_for(version, files)
    signature = sign(seed, body)
    upload_base = release["upload_url"].split("{")[0]
    for name, data, kind in ((updates.MANIFEST, body, "application/json"), (updates.SIGNATURE, signature, "text/plain")):
        if name in assets:
            call("DELETE", f"{api}/releases/assets/{assets[name]['id']}", auth=auth)
        status, raw = call("POST", f"{upload_base}?name={name}", data, kind, auth)
        if status not in (200, 201):
            raise SystemExit(f"{name} could not be added to the release ({status}).")
        print(f"added {name} to {tag}", flush=True)
    print(f"{tag} is signed: copies of JARVIS will install it.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sign a JARVIS release.")
    parser.add_argument("tag", nargs="?", help="the release to sign, such as v0.1.4")
    parser.add_argument("--commit", default="", help="the commit you reviewed, all 40 characters: the packages must hold exactly its files")
    parser.add_argument("--accept", action="append", default=[], metavar="FINGERPRINT", help="confirm the SHA-256 of a part that cannot be compared with the commit (can be given again)")
    parser.add_argument("--repo", default=updates.repo_name(updates.DEFAULTS["repo"]))
    parser.add_argument("--new-key", action="store_true", help="make the signing key (once)")
    parser.add_argument("--replace", action="store_true", help="with --new-key: replace an existing key")
    parser.add_argument("--export-key", action="store_true", help="print the private key, to keep it safe")
    args = parser.parse_args(argv)
    if args.new_key:
        if secrets._cred_read(KEY_NAME) and not args.replace:
            raise SystemExit("There is a signing key already. Copies of JARVIS trust only that one; --replace makes a new one anyway.")
        seed = random.token_bytes(32)
        secrets.store(KEY_NAME, seed.hex())
        if secrets._cred_read(KEY_NAME) != seed.hex():
            raise SystemExit("The key could not be saved in this computer's key store.")
        print("The private key is in this computer's key store. Keep a copy (--export-key) somewhere safe, such as a password manager.")
        print("Put this public key into PUBLIC_KEY in jcc/updates.py:")
        print(ed25519.public_key(seed).hex())
        return 0
    if args.export_key:
        print(private_key().hex())
        return 0
    if not args.tag:
        parser.error("give a release tag, such as v0.1.4")
    sign_release(args.tag, args.repo, args.commit, args.accept)
    return 0


if __name__ == "__main__":
    sys.exit(main())
