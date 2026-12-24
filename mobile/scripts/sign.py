"""Signs an Android app that GitHub built, with the owner's own key. python sign.py <built.apk> <JARVIS-phone.apk>
JARVIS Hands is signed the same way (JARVIS-Hands-test.apk, JARVIS-Hands.apk). It has to be the same key: the two apps know each other by it.

The key lives outside every repository (JARVIS_PHONE_SIGNING, or the folder JARVIS-phone-signing in the home folder:
jarvis-phone.p12 and password.txt). Every update has to be signed with the same one, or phones refuse it.
Phones need only the 64-bit ARM parts, so the emulator's are left out and the file is about half the size."""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

FINGERPRINT = "097164ec07d150e5acbc0f65aef827b48a95207de1c980143495" "8dc5ccd81552"      # (public: it is in every signed app)


def tools() -> Path:
    sdk = Path(os.environ.get("ANDROID_HOME") or Path.home() / "AppData/Local/Android/Sdk")
    found = sorted((sdk / "build-tools").iterdir(), key=lambda p: [int(x) for x in p.name.split(".") if x.isdigit()])
    return found[-1]


def run(*args) -> str:
    done = subprocess.run([str(a) for a in args], capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{Path(str(args[0])).name} did not work:\n{done.stdout}{done.stderr}")
    return done.stdout


def main(built: Path, out: Path) -> None:
    keys = Path(os.environ.get("JARVIS_PHONE_SIGNING") or Path.home() / "JARVIS-phone-signing")
    bin_, win = tools(), os.name == "nt"
    signer = ["java", "-jar", bin_ / "lib" / "apksigner.jar"]
    with tempfile.TemporaryDirectory() as folder:
        slim, flat = Path(folder) / "slim.apk", Path(folder) / "flat.apk"
        with zipfile.ZipFile(built) as had, zipfile.ZipFile(slim, "w") as new:
            for item in had.infolist():
                name = item.filename
                if name.startswith("lib/") and not name.startswith("lib/arm64-v8a/"):
                    continue
                if name.startswith("META-INF/") and name.endswith((".SF", ".RSA", ".EC", ".DSA", "MANIFEST.MF")):
                    continue
                new.writestr(item, had.read(item), compress_type=item.compress_type)
        run(bin_ / ("zipalign.exe" if win else "zipalign"), "-P", "16", "-f", "4", slim, flat)
        run(*signer, "sign", "--ks", keys / "jarvis-phone.p12", "--ks-type", "PKCS12", "--ks-key-alias", "jarvis-phone",
            "--ks-pass", f"file:{keys / 'password.txt'}", "--v4-signing-enabled", "false", flat)
        said = run(*signer, "verify", "--print-certs", flat)
        if FINGERPRINT not in said.lower():
            raise SystemExit("That is not the key this app has always been signed with. Nothing was written.")
        shutil.copyfile(flat, out)
    print(f"{out} ({out.stat().st_size / 1e6:.0f} MB) is signed.")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
