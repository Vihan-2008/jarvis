#!/usr/bin/env bash
# Installs JARVIS for the current Mac user. No administrator password is needed.
#
#   bash install.sh [--install-dir DIR] [--vault DIR] [--bundle-dir DIR] [--no-app]
#                   [--install-obsidian | --no-obsidian] [--wake-word | --no-wake-word]
#                   [--login | --no-login] [--quiet] [--progress] [--source DIR] [--python PATH]
#
# What it does, in order:
#   1. Finds python3, version 3.11 or newer. If there is none it says how to get one and stops.
#   2. Copies the app's files into --install-dir (default ~/Applications/JARVIS). Run again over an existing install
#      it upgrades it: config/local.toml and every other file the installer did not put there are kept.
#   3. Writes ".python" in the install folder: one line, the full path of the python3 it found.
#   4. Optionally sets up "Hey JARVIS": a Python environment of JARVIS's own inside the install folder with the two
#      packages the wake word needs (numpy, onnxruntime), and the wake word's small model, fetched and checked.
#   5. Installs JARVIS's small Mac programs (the one that tells the Mac's own sound from your voice, and the
#      menu-bar icon with its shortcuts): built here when Apple's command line tools are installed, otherwise the
#      ready-built ones from the download.
#   6. Runs "python3 -m jcc.firstrun" to set up the notes vault (JARVIS's own, or the folder named with --vault).
#   7. Makes JARVIS.app, which shows JARVIS in a window of its own (on macOS 12 or older: a plain app that starts JARVIS,
#      whose page then opens in a window of Chrome, Edge or Brave): in the Applications
#      folder (/Applications) when this account may write there, as most can without a password, otherwise in
#      ~/Applications; or in --bundle-dir. An upgrade keeps it where it was.
#   8. With --login: starts JARVIS in the background when you log in, so the menu-bar icon and the shortcuts work without
#      opening it first (a LaunchAgent in ~/Library/LaunchAgents; the uninstaller removes it). Off unless asked for, as on
#      Windows: "Start JARVIS at login" in the icon's menu turns it on and off. An upgrade keeps it as it was.
#   9. With --install-obsidian installs Obsidian (Homebrew, or opens its download page).
#  10. Writes uninstall.sh into the install folder, and offers to open JARVIS.
#
# What is big (JARVIS's own Python, the program that is JARVIS.app) is unpacked beside what is there before anything is
# changed, and a JARVIS that is open stays open until then. If it stops half-way, a first install is taken away again;
# with --progress (how "Install JARVIS" runs it) a JARVIS that was there is put back.
#
# It is run on a real Mac at GitHub for every change: once with --quiet, and once from the downloaded package through
# "Install JARVIS.command" with its questions answered, then opened and uninstalled. Bash 3.2 (the one macOS ships) is
# enough.
set -euo pipefail

INSTALL_DIR="$HOME/Applications/JARVIS"
BUNDLE_DIR=""
VAULT=""
MAKE_APP=1
OBSIDIAN="no"
WAKE="ask"
LOGIN="ask"
QUIET=0
OPEN_AFTER=0
PROGRESS=0
GIVEN_DIR=0
SOURCE=""
PYTHON=""

say() { printf '%s\n' "$*"; }
# For the window of "Install JARVIS" (install_window.swift): "@@at 40", "@@now Copying JARVIS", "@@changing" (from here
# on it cannot be stopped), "@@problem ...", "@@space MB".
tell() { if [ "$PROGRESS" = 1 ]; then printf '@@%s\n' "$*"; fi; }
fail() { tell "problem ${*/ (see the message above)/}"; printf 'JARVIS setup stopped: %s\n' "$*" >&2; exit 1; }

work="$(mktemp -d)"
installed=0 changed=0 upgrade=0 turn="" fresh_app="" old_app="" old_python="" bundle="" made_bundle=0
undo() {   # always, at the end: tidies up, and takes back what was done when it stopped half-way
  local code=$? name
  trap '' TERM INT
  set +e
  if [ "$installed" = 0 ] && [ -n "${ours:-}" ]; then
    rm -rf "$INSTALL_DIR/runtime/python.new"
    if [ "$upgrade" = 0 ]; then
      rm -rf "$INSTALL_DIR"
      if [ "$made_bundle" = 1 ]; then rm -rf "$bundle"; fi
    elif [ "$changed" = 1 ]; then
      if [ -n "$old_python" ] && [ -d "$old_python" ]; then rm -rf "$INSTALL_DIR/runtime/python"; mv "$old_python" "$INSTALL_DIR/runtime/python"; fi
      if [ -n "$old_app" ] && [ -d "$old_app" ]; then rm -rf "$bundle"; mv "$old_app" "$bundle"; fi
      if [ -d "$work/before" ]; then
        while IFS= read -r name; do [ -e "$work/before/$name" ] || rm -f "$INSTALL_DIR/$name"; done < "$work/files"
        cp -pR "$work/before/." "$INSTALL_DIR/"
      fi
      if [ "$PROGRESS" = 1 ] && [ "${stopped:-0}" = 1 ] && [ -d "$bundle" ]; then open "$bundle"; fi
    fi
  fi
  [ -n "$fresh_app" ] && rm -rf "$fresh_app"
  if [ "$installed" = 1 ]; then rm -rf "$INSTALL_DIR"/runtime/python.old-*; [ -n "$old_app" ] && rm -rf "$old_app"; fi
  rm -rf "$work"
  if [ -n "$turn" ]; then
    [ "$installed" = 1 ] && { tr -d '\r' < "$SOURCE/VERSION" | head -n 1 > "$turn.done"; } 2>/dev/null
    rm -rf "$turn"
  fi
  exit "$code"
}
trap undo EXIT
trap 'exit 143' TERM INT

while [ $# -gt 0 ]; do
  case "$1" in
    --install-dir) INSTALL_DIR="${2:?--install-dir needs a folder}"; GIVEN_DIR=1; shift 2 ;;
    --vault) VAULT="${2:?--vault needs a folder}"; shift 2 ;;
    --bundle-dir) BUNDLE_DIR="${2:?--bundle-dir needs a folder}"; shift 2 ;;
    --no-app) MAKE_APP=0; shift ;;
    --install-obsidian) OBSIDIAN="yes"; shift ;;
    --no-obsidian) OBSIDIAN="no"; shift ;;
    --wake-word) WAKE="yes"; shift ;;
    --no-wake-word) WAKE="no"; shift ;;
    --login) LOGIN="yes"; shift ;;
    --no-login) LOGIN="no"; shift ;;
    --quiet) QUIET=1; shift ;;
    --open) OPEN_AFTER=1; shift ;;
    --progress) PROGRESS=1; shift ;;
    --source) SOURCE="${2:?--source needs a folder}"; shift 2 ;;
    --python) PYTHON="${2:?--python needs a path}"; shift 2 ;;
    -h|--help) sed -n '2,33p' "$0"; exit 0 ;;
    *) fail "unknown option: $1 (try --help)" ;;
  esac
done

ask_yes() {   # ask_yes "Question" default(y|n)
  if [ "$QUIET" = 1 ]; then [ "$2" = y ]; return; fi
  local hint="[y/N]"; [ "$2" = y ] && hint="[Y/n]"
  local answer=""
  read -r -p "$1 $hint " answer || true
  [ -z "$answer" ] && answer="$2"
  case "$answer" in [Yy]*) return 0 ;; *) return 1 ;; esac
}

# --------------------------------------------------------------------------------------------------------- source
here="$(cd "$(dirname "$0")" && pwd)"
if [ -z "$SOURCE" ]; then
  # The app's files sit beside this script in the downloaded package. Run from a copy of the repository, the
  # script is in installer/mac and the app is two folders up.
  for candidate in "$here" "$(cd "$here/../.." && pwd)"; do
    if [ -f "$candidate/jcc/__init__.py" ]; then SOURCE="$candidate"; break; fi
  done
fi
[ -n "$SOURCE" ] && [ -f "$SOURCE/jcc/__init__.py" ] || fail "could not find the JARVIS app files (a \"jcc\" folder). Use --source to say where they are."
SOURCE="$(cd "$SOURCE" && pwd)"

# --------------------------------------------------------------------------------------------------------- Python
good_python() {   # prints the interpreter's full path when it is Python 3.11 or newer
  "$1" -c 'import sys; assert sys.version_info >= (3, 11); print(sys.executable)' 2>/dev/null
}
find_python() {
  if [ -n "$PYTHON" ]; then good_python "$PYTHON"; return; fi
  local candidate
  for candidate in /opt/homebrew/bin/python3 /usr/local/bin/python3 \
      /Library/Frameworks/Python.framework/Versions/Current/bin/python3 "$(command -v python3 || true)"; do
    [ -n "$candidate" ] && [ -x "$candidate" ] || continue
    # /usr/bin/python3 is a placeholder until Apple's command line tools are installed, and calling it then pops up
    # an installer window. Use it only when those tools are there.
    if [ "$candidate" = /usr/bin/python3 ] && ! xcode-select -p >/dev/null 2>&1; then continue; fi
    if good_python "$candidate"; then return 0; fi
  done
  return 1
}

if [ "$GIVEN_DIR" = 0 ]; then
  # Installing again updates the JARVIS that is there (the one that starts at login), wherever it is; never a second one.
  # Only a folder this installer made counts (its list of files is there).
  agent_plist="$HOME/Library/LaunchAgents/local.jarvis.background.plist"
  earlier="$(/usr/libexec/PlistBuddy -c 'Print :WorkingDirectory' "$agent_plist" 2>/dev/null || true)"
  if [ -n "$earlier" ] && [ -f "$earlier/jcc/__init__.py" ] && [ -f "$earlier/.jarvis-files" ]; then INSTALL_DIR="$earlier"; fi
fi
say "Installing JARVIS for this Mac user (no administrator password needed)."
# JARVIS brings its own Python (both kinds of Mac): the one for this Mac's chip is used, unless --python says otherwise.
bundled=""
if [ -z "$PYTHON" ] && [ -f "$SOURCE/runtime/VERSION" ]; then
  chip="$(uname -m)"
  [ "$(sysctl -n sysctl.proc_translated 2>/dev/null || echo 0)" = 1 ] && chip=arm64      # (an Apple-silicon Mac running this under Rosetta)
  case "$chip" in arm64) bundled="$SOURCE/runtime/python-arm64.tar.gz" ;; *) bundled="$SOURCE/runtime/python-x86_64.tar.gz" ;; esac
  [ -f "$bundled" ] || bundled=""
fi
if [ -n "$bundled" ]; then
  PY="(JARVIS's own, for this Mac: $(basename "$bundled"))"
  say "JARVIS brings its own Python, so nothing else needs to be installed."
elif ! PY="$(find_python)" || [ -z "$PY" ]; then
  say "JARVIS needs Python 3.11 or newer, and none was found on this Mac."
  say "Get it from https://www.python.org/downloads/macos/ or, with Homebrew, run: brew install python"
  say "Then run this installer again."
  exit 1
fi
say "Using Python: $PY"
# The Python from python.org has no list of trusted certificates until its "Install Certificates" step is run, and then
# every download fails. macOS keeps such a list itself; it is used where Python has none (JARVIS does the same itself).
if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ] && \
   ! "$PY" -c 'import os, ssl, sys; p = ssl.get_default_verify_paths(); sys.exit(0 if p.cafile and os.path.isfile(p.cafile) else 1)' 2>/dev/null; then
  export SSL_CERT_FILE=/etc/ssl/cert.pem
fi

# ---------------------------------------------------------------------------------------------------------- files
mkdir -p "$INSTALL_DIR"
INSTALL_DIR="$(cd "$INSTALL_DIR" && pwd)"
# One installer at a time in this folder. Up to 1.3.1, opening JARVIS during an update could begin a second one, and the
# two spoiled each other's work. The second waits, and leaves what the first has just put in place alone.
turns="${TMPDIR:-/tmp}/jarvis-install-$(id -u)-$(printf '%s' "$INSTALL_DIR" | cksum | tr -d ' ')"
waited=0
until mkdir "$turns" 2>/dev/null; do
  holder="$(cat "$turns/pid" 2>/dev/null || true)"
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then       # (it was cut off)
    mv "$turns" "$work/cut-off-$waited" 2>/dev/null || true
  elif [ "$waited" -ge 600 ] || { [ -z "$holder" ] && [ "$waited" -ge 20 ]; }; then
    mv "$turns" "$work/given-up-$waited" 2>/dev/null || true
  else
    [ "$waited" -gt 0 ] || say "Another installer is at work in this folder, so this one waits for it."
    sleep 1
  fi
  waited=$((waited + 1))
  [ "$waited" -lt 620 ] || break                      # (it never waits for ever)
done
printf '%s\n' "$$" > "$turns/pid" || true
turn="$turns"
if [ "$waited" -gt 0 ] && [ "$QUIET" = 1 ] && [ -f "$turn.done" ] && [ -f "$INSTALL_DIR/VERSION" ] && \
   [ "$(cat "$turn.done")" = "$(tr -d '\r' < "$SOURCE/VERSION" | head -n 1)" ] && [ "$(tr -d '\r' < "$INSTALL_DIR/VERSION" | head -n 1)" = "$(tr -d '\r' < "$SOURCE/VERSION" | head -n 1)" ]; then
  say "The other installer has just put JARVIS $(cat "$turn.done") in place, so there is nothing left to do."
  exit 0
fi
rm -f "$turn.done"
[ -f "$INSTALL_DIR/jcc/__init__.py" ] && upgrade=1
if [ "$upgrade" = 0 ] && [ -n "$(ls -A "$INSTALL_DIR")" ]; then
  fail "the folder $INSTALL_DIR already has other files in it and is not a JARVIS install. Choose an empty folder with --install-dir."
fi
ours=1                                                # (from here on what is in it is this installer's to take away)
if [ "$upgrade" = 1 ]; then tell "updating $INSTALL_DIR"; else tell "folder $INSTALL_DIR"; fi

# Enough room for the app and its own Python?
free_mb="$(df -Pm "$INSTALL_DIR" | awk 'NR==2 {print $4}')"
need_mb=300
[ -f "$SOURCE/runtime/DESKTOP" ] && need_mb=800
if [ -n "$free_mb" ] && [ "$free_mb" -lt "$need_mb" ]; then
  tell "space $((need_mb - free_mb))"
  fail "JARVIS needs about $need_mb MB free, and there is ${free_mb} MB. Free some space (for example, empty the Trash), then run the installer again."
fi
# ---- what is big, unpacked beside what is there
new_python="" python_now="$PY"
if [ -n "$bundled" ]; then
  # Only when it is new or another version. (A JARVIS, or an update, still running on the old one is not disturbed.)
  target="$INSTALL_DIR/runtime/python"
  want="$(head -n 1 "$SOURCE/runtime/VERSION")-$(basename "$bundled")"
  have="$(head -n 1 "$target/.jarvis-runtime" 2>/dev/null || true)"
  if [ "$have" = "$want" ] && [ -x "$target/bin/python3" ]; then
    say "JARVIS's own Python is already in place."
    python_now="$target/bin/python3"
  else
    say "Unpacking JARVIS's own Python..."
    new_python="$INSTALL_DIR/runtime/python.new"
    rm -rf "$new_python" && mkdir -p "$new_python"
    tar -xzf "$bundled" -C "$new_python" --strip-components 1 || fail "JARVIS's own Python could not be unpacked. Check there is free space, then run the installer again."
    printf '%s\n' "$want" > "$new_python/.jarvis-runtime"
    xattr -dr com.apple.quarantine "$new_python" 2>/dev/null || true
    python_now="$new_python/bin/python3"
  fi
  good_python "$python_now" >/dev/null || fail "JARVIS's own Python does not start on this Mac ($(uname -m)). Please report this, with the macOS version."
fi
tell "at 20"
tell "now Unpacking the window"
# ---- JARVIS.app: where it goes, and the program that is it, made ready beside the one that is there
sign_app() {   # sign_app <bundle>
  # Signed here, on this Mac ("ad hoc": no Apple certificate is involved), so macOS knows JARVIS as one and the same app
  # from one opening to the next. What came in the download is not marked as downloaded any more: you chose to install it.
  xattr -dr com.apple.quarantine "$1" 2>/dev/null || true
  if ! codesign --force --deep -s - "$1" >/dev/null 2>&1; then
    say "JARVIS.app could not be signed on this Mac; macOS may ask about it more often."
    return 1
  fi
}
unpack_desktop() {   # leaves the app, signed, in $fresh_app
  local app
  say "Unpacking JARVIS's window program..."
  fresh_app="$BUNDLE_DIR/.jarvis-new-$$"
  rm -rf "$fresh_app"
  if [ "$PROGRESS" = 1 ]; then
    "$python_now" -I "$SOURCE/runtime/unpack.py" "$desktop" "$fresh_app" --progress 2>"$work/desktop.err" | while IFS= read -r done_; do tell "at $((20 + done_ * 45 / 100))"; done
  else
    "$python_now" -I "$SOURCE/runtime/unpack.py" "$desktop" "$fresh_app" 2>"$work/desktop.err"
  fi || { say "JARVIS's window program could not be unpacked, so JARVIS opens in a browser window. $(tail -n 1 "$work/desktop.err" 2>/dev/null || true)"; return 1; }
  app="$fresh_app/JARVIS.app"
  printf '%s\n' "$INSTALL_DIR" > "$app/Contents/Resources/install-dir"
  sign_app "$app"
}
app_ready=""                                          # "there" (nothing to do), "new" (in $fresh_app) or "" (the plain app)
if [ "$MAKE_APP" = 1 ]; then
  if [ -z "$BUNDLE_DIR" ]; then
    earlier="$(head -n 1 "$INSTALL_DIR/.app-bundle" 2>/dev/null || true)"
    if [ -n "$earlier" ] && [ -f "$earlier/Contents/MacOS/JARVIS" ]; then BUNDLE_DIR="$(dirname "$earlier")"     # (an upgrade: where it was)
    elif [ -d /Applications ] && [ -w /Applications ]; then BUNDLE_DIR="/Applications"
    else BUNDLE_DIR="$HOME/Applications"; fi
  fi
  mkdir -p "$BUNDLE_DIR"
  bundle="$BUNDLE_DIR/JARVIS.app"
  # JARVIS.app is the program that shows JARVIS's window (installer/desktop_runtime.py), made for both kinds of Mac. It
  # is put in place only when it is not there yet or is another version: left alone, it stays the same app to macOS, and
  # what you allowed it (the microphone, Accessibility) stays allowed from one update of JARVIS to the next.
  desktop="" want_desktop="$(head -n 1 "$SOURCE/runtime/DESKTOP" 2>/dev/null || true)"
  if [ -n "$want_desktop" ]; then
    chip="$(uname -m)"
    [ "$(sysctl -n sysctl.proc_translated 2>/dev/null || echo 0)" = 1 ] && chip=arm64
    desktop="$SOURCE/runtime/desktop-$chip.pack"
    [ -f "$desktop" ] || desktop=""
  fi
  macos="$(sw_vers -productVersion 2>/dev/null | cut -d. -f1)"
  if [ -n "$desktop" ] && [ "${macos:-0}" -lt 13 ]; then
    say "JARVIS's own window needs macOS 13 or newer. On this Mac JARVIS opens in a window of Chrome, Edge or Brave."
    desktop=""
  fi
  resources="$bundle/Contents/Resources"
  if [ -n "$desktop" ] && [ "$(head -n 1 "$resources/jarvis-desktop" 2>/dev/null || true)" = "$want_desktop" ] && \
     [ "$(cat "$resources/install-dir" 2>/dev/null || true)" = "$INSTALL_DIR" ] && codesign --verify --deep "$bundle" >/dev/null 2>&1; then
    say "JARVIS's window program is already in place."
    app_ready=there
  elif [ -n "$desktop" ] && unpack_desktop; then
    app_ready=new
  fi
fi

# ---- from here on what is there is changed
tell "changing"
tell "at 72"
tell "now Copying JARVIS"
# A JARVIS already running from this folder (installing again, or over an older version) is stopped first, so it does
# not go on running the old files; it is opened again at the end.
stopped=0
if [ -f "$INSTALL_DIR/jcc/__init__.py" ]; then
  app_there="$(head -n 1 "$INSTALL_DIR/.app-bundle" 2>/dev/null || true)"
  app_there="${app_there:-/no JARVIS.app yet}"
  for pid in $(pgrep -f 'jcc(\.| )(desktop|gui|tray|local_history|cloud_memory|maintenance)|jarvis-menu|jarvis-sound-level|jarvis-marks|JARVIS\.app/Contents/' 2>/dev/null || true); do
    where="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1 || true)"
    program="$(ps -o command= -p "$pid" 2>/dev/null || true)"
    case "$where/ $program" in
      "$INSTALL_DIR"/*|*"$INSTALL_DIR/"*|*"$app_there/Contents/"*) kill "$pid" 2>/dev/null || true; stopped=1 ;;
    esac
  done
  if [ "$stopped" = 1 ]; then say "Stopped the JARVIS that was running, so it can be replaced."; sleep 2; fi
fi

changed=1
if [ -n "$new_python" ]; then
  # Swapped in: the old one goes at the very end, when everything worked.
  if [ -d "$target" ]; then old_python="$INSTALL_DIR/runtime/python.old-$$"; mv "$target" "$old_python"; fi
  mv "$new_python" "$target"
fi
if [ -n "$bundled" ]; then PY="$target/bin/python3"; say "Using Python: $PY"; fi

# Files that are never copied: the person's own settings, build and test material, the owner's deployment tool.
( cd "$SOURCE" && find . -type f \
    ! -path './.git/*' ! -path './.github/*' ! -path './.claude/*' ! -path './tests/*' ! -path './installer/*' ! -path './runtime/*' \
    ! -path './website/*' ! -path './dist/*' ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name '.DS_Store' \
    ! -path './LEDGER.md' ! -path './scripts/deploy.py' ! -path './config/local.toml' ! -path './.python' \
    ! -path './.jarvis-files' ! -path './.app-bundle' ! -path './install.sh' ! -path './uninstall.sh' \
    ! -path './Install JARVIS.command' ! -path './sound_level.swift' ! -path './menu_bar.swift' ! -path './marks.swift' ! -path './launcher.swift' ! -path './.venv/*' \
    ! -path './.login-agent' ! -path './Read me first.txt' | sed 's|^\./||' | LC_ALL=C sort ) > "$work/files"

if [ "$SOURCE" != "$INSTALL_DIR" ]; then
  if [ "$upgrade" = 1 ] && [ "$PROGRESS" = 1 ]; then
    # The version before, kept until this one is in place.
    mkdir -p "$work/before"
    { cat "$work/files" "$INSTALL_DIR/.jarvis-files" 2>/dev/null || true; printf '%s\n' .jarvis-files .python .app-bundle uninstall.sh; } | LC_ALL=C sort -u | while IFS= read -r name; do
      case "$name" in ""|/*|*..*) continue ;; esac
      if [ -f "$INSTALL_DIR/$name" ]; then mkdir -p "$work/before/$(dirname "$name")"; cp -p "$INSTALL_DIR/$name" "$work/before/$name"; fi
    done
  fi
  # A plain copy loop: newer macOS versions ship a different rsync, and cp behaves the same everywhere.
  while IFS= read -r name; do
    mkdir -p "$INSTALL_DIR/$(dirname "$name")"
    cp -p "$SOURCE/$name" "$INSTALL_DIR/$name"
  done < "$work/files"
  # A file an earlier version shipped and this one does not would otherwise linger and could still be imported.
  # Only files named in the earlier list are removed: anything the person added is never touched.
  if [ -f "$INSTALL_DIR/.jarvis-files" ]; then
    LC_ALL=C sort "$INSTALL_DIR/.jarvis-files" > "$work/old"
    LC_ALL=C comm -23 "$work/old" "$work/files" | while IFS= read -r stale; do
      case "$stale" in ""|/*|*..*) continue ;; esac
      [ -f "$INSTALL_DIR/$stale" ] && rm -f "$INSTALL_DIR/$stale"
    done
  fi
  cp "$work/files" "$INSTALL_DIR/.jarvis-files"
  uninstaller=""
  for candidate in "$here/uninstall.sh" "$SOURCE/installer/mac/uninstall.sh"; do
    if [ -f "$candidate" ]; then uninstaller="$candidate"; break; fi
  done
  [ -n "$uninstaller" ] || fail "uninstall.sh is missing from the installer package."
  cp "$uninstaller" "$INSTALL_DIR/uninstall.sh"
  chmod 755 "$INSTALL_DIR/uninstall.sh"
fi
if [ "$upgrade" = 1 ]; then say "Upgraded the app in $INSTALL_DIR (your settings and your own files there were kept)."
else say "Copied the app to $INSTALL_DIR."; fi
printf '%s\n' "$PY" > "$INSTALL_DIR/.python"

# ------------------------------------------------------------------------------------------- "Hey JARVIS" (optional)
# The wake word is heard by a small model that runs on this Mac. It needs two Python packages (numpy, onnxruntime) and
# three model files (about 4 MB), fetched from where their makers publish them and checked before they are kept. The
# packages go into a Python environment of JARVIS's own inside the install folder, so nothing else on the Mac changes.
venv="$INSTALL_DIR/.venv"
has_wake() { [ -x "$venv/bin/python" ] && "$venv/bin/python" -c 'import numpy, onnxruntime' >/dev/null 2>&1; }
want_wake=0 wake_later=0
if has_wake; then want_wake=1                     # set up by an earlier install: kept, and brought up to date below
elif [ "$WAKE" = yes ] && [ "$PROGRESS" = 1 ]; then wake_later=1      # (fetched once JARVIS is open: nobody waits for it)
elif [ "$WAKE" = yes ]; then want_wake=1
elif [ "$WAKE" = ask ] && [ "$QUIET" = 0 ]; then
  say ""
  say 'JARVIS can listen for "Hey JARVIS" with a small model that runs on this Mac. Setting it up downloads two Python'
  say "packages (about 60 MB) and the model (4 MB; its makers allow non-commercial use)."
  if ask_yes 'Set up "Hey JARVIS"?' y; then want_wake=1; fi
fi
if [ "$want_wake" = 1 ]; then
  if { has_wake || "$PY" -m venv "$venv" >/dev/null 2>&1; } && \
     "$venv/bin/python" -m pip install --quiet --disable-pip-version-check numpy onnxruntime; then
    PY="$venv/bin/python"
    printf '%s\n' "$PY" > "$INSTALL_DIR/.python"
    if ( cd "$INSTALL_DIR" && "$PY" scripts/get_wake_word.py ); then
      say '"Hey JARVIS" is set up. Switch it on in JARVIS under Settings, Voice.'
    else
      say 'The wake word model could not be fetched, so "Hey JARVIS" stays off. To try again later, run in the install folder:'
      say "  \"$PY\" scripts/get_wake_word.py"
    fi
  else
    say 'The Python packages for the wake word could not be installed, so "Hey JARVIS" stays off. Everything else works.'
    has_wake || rm -rf "$venv"
  fi
fi

tell "at 82"
tell "now Adding JARVIS to your apps"
# ------------------------------------------------------------------------------- JARVIS's small Mac programs
# jarvis-sound-level reports how loud the Mac's own sound is (and nothing else), so a film is not taken for you.
# jarvis-menu is the icon in the menu bar and the keyboard shortcuts that work from any app.
# jarvis-marks shows on the screen what JARVIS is doing in other apps, and points at a button when you ask where it is.
# Each is built here when Apple's command line tools are installed; otherwise the ready-built one from the download
# is used.
can_build=0
if xcode-select -p >/dev/null 2>&1 && xcrun -f swiftc >/dev/null 2>&1; then can_build=1; fi
install_program() {   # install_program <program> <source file> <what it is for>
  local program="$INSTALL_DIR/bin/$1" swift_source="" candidate
  for candidate in "$here/$2" "$SOURCE/installer/mac/$2"; do
    if [ -f "$candidate" ]; then swift_source="$candidate"; break; fi
  done
  if [ "$can_build" = 1 ] && [ -n "$swift_source" ]; then
    mkdir -p "$INSTALL_DIR/bin"
    if xcrun swiftc -O -o "$program.new" "$swift_source" >/dev/null 2>&1; then
      mv -f "$program.new" "$program"
    else
      rm -f "$program.new"
    fi
  fi
  if [ -f "$program" ]; then
    chmod 755 "$program"
    # A program that arrived in a download is marked by macOS and refused when another program starts it. This one
    # is part of what you are installing, so the mark is taken off this one file.
    xattr -d com.apple.quarantine "$program" 2>/dev/null || true
    say "Installed $3."
  else
    say "Not installed: $3 (it needs Apple's command line tools). JARVIS works without it."
  fi
}
install_program jarvis-sound-level sound_level.swift "the helper that tells the Mac's own sound from your voice"
install_program jarvis-menu menu_bar.swift "the menu-bar icon and the keyboard shortcuts that work from any app"
install_program jarvis-marks marks.swift "the line and the marks that show on the screen what JARVIS is doing"
install_program jarvis-launcher launcher.swift "the program that starts JARVIS when you click its icon"

# ---------------------------------------------------------------------------------------------------------- vault
# Without --vault: the one that is in use, or on a first install JARVIS's own, beside its data. It needs no other program.
firstrun=(-m jcc.firstrun --app-dir "$INSTALL_DIR" --yes)
if [ -n "$VAULT" ]; then
  firstrun+=(--vault "$VAULT")
fi
if [ "$QUIET" = 1 ] || [ -z "$VAULT" ]; then firstrun+=(--no-open); fi
( cd "$INSTALL_DIR" && "$PY" "${firstrun[@]}" ) || fail "setting up your notes did not finish (see the message above)."

# -------------------------------------------------------------------------------------------------------- the app
plain_app() {   # without that program: an app that only starts JARVIS, whose page then opens in a browser's app window
  local version iconset made_icon size twice
  version="$(head -n 1 "$INSTALL_DIR/VERSION" 2>/dev/null | tr -d '\r' || true)"; version="${version:-0.0.0}"
  rm -rf "$bundle/Contents/Frameworks"
  mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
  cat > "$bundle/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>JARVIS</string>
  <key>CFBundleDisplayName</key><string>JARVIS</string>
  <key>CFBundleIdentifier</key><string>local.jarvis.desktop</string>
  <key>CFBundleExecutable</key><string>JARVIS</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>${version}</string>
  <key>CFBundleVersion</key><string>${version}</string>
  <key>LSMinimumSystemVersion</key><string>11.0</string>
  <key>NSCameraUsageDescription</key><string>JARVIS shows your camera in a panel when you ask for it.</string>
  <key>NSMicrophoneUsageDescription</key><string>JARVIS listens when you talk to it, and for "Hey JARVIS" when you have switched that on.</string>
  <key>NSAppleEventsUsageDescription</key><string>JARVIS opens and works in other apps when you ask it to.</string>
  <key>NSDocumentsFolderUsageDescription</key><string>JARVIS keeps its memory as notes in a folder you chose, and reads and writes them there.</string>
  <key>NSDesktopFolderUsageDescription</key><string>JARVIS opens and reads files on your Desktop when you ask it to.</string>
  <key>NSDownloadsFolderUsageDescription</key><string>JARVIS opens and reads files in Downloads when you ask it to.</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
PLIST
  # JARVIS's icon: drawn by JARVIS itself at each size a Mac icon holds, and put together by the Mac's own iconutil.
  iconset="$work/AppIcon.iconset"
  made_icon=0
  mkdir -p "$iconset"
  if ( cd "$INSTALL_DIR" && "$PY" -m jcc.icon "$iconset/icon_512x512@2x.png" 1024 ); then
    made_icon=1
    for size in 16 32 128 256 512; do
      sips -z "$size" "$size" "$iconset/icon_512x512@2x.png" --out "$iconset/icon_${size}x${size}.png" >/dev/null 2>&1 || made_icon=0
      [ "$size" = 512 ] && continue
      twice=$((size * 2))
      sips -z "$twice" "$twice" "$iconset/icon_512x512@2x.png" --out "$iconset/icon_${size}x${size}@2x.png" >/dev/null 2>&1 || made_icon=0
    done
  fi
  if [ "$made_icon" = 1 ] && iconutil -c icns "$iconset" -o "$bundle/Contents/Resources/AppIcon.icns" 2>"$work/icon.err"; then
    touch "$bundle"                                   # (so Finder shows the new icon at once)
  else
    say "The app's icon could not be made, so JARVIS.app has the plain icon. $(head -n 1 "$work/icon.err" 2>/dev/null || true)"
  fi
  # The program inside the app: a real one (launcher.swift), which macOS asks for by name when JARVIS needs the
  # Documents folder or the microphone, and remembers. It reads the install folder from this file.
  printf '%s\n' "$INSTALL_DIR" > "$bundle/Contents/Resources/install-dir"
  rm -f "$bundle/Contents/MacOS/JARVIS"
  if [ -x "$INSTALL_DIR/bin/jarvis-launcher" ]; then
    cp "$INSTALL_DIR/bin/jarvis-launcher" "$bundle/Contents/MacOS/JARVIS"
  else
    # Without it (no Apple command line tools and no ready-built copy): the shell script JARVIS.app used to hold.
    # printf %q quotes the install folder so any folder name is safe in the script.
    {
      printf '#!/bin/bash\n'
      printf '# Starts JARVIS from its install folder. Written by the JARVIS installer.\n'
      printf 'cd %q || exit 1\n' "$INSTALL_DIR"
      printf 'PY="$(head -n 1 .python 2>/dev/null || true)"\n'
      printf '[ -x "$PY" ] || PY="$(command -v python3)"\n'
      printf 'mkdir -p "$HOME/Library/Logs/JARVIS"\n'
      printf 'exec "$PY" -m jcc.desktop "$@" >>"$HOME/Library/Logs/JARVIS/launcher.log" 2>&1\n'
    } > "$bundle/Contents/MacOS/JARVIS"
    say "JARVIS.app holds a small script instead of its own program (Apple's command line tools would build the program)."
  fi
  chmod 755 "$bundle/Contents/MacOS/JARVIS"
  sign_app "$bundle" || true
}
if [ "$MAKE_APP" = 1 ]; then
  [ -e "$bundle" ] || made_bundle=1
  if [ "$app_ready" = new ]; then
    # Swapped in, so one that is there is never left half-replaced.
    if [ -e "$bundle" ] && "$PY" -I -c 'import ctypes, os, sys; a, b = map(os.fsencode, sys.argv[1:]); sys.exit(ctypes.CDLL(None).renamex_np(a, b, 2) != 0)' \
         "$fresh_app/JARVIS.app" "$bundle" 2>/dev/null; then
      # Both changed places in one step (RENAME_SWAP), so there is a JARVIS.app even if the Mac goes off right now.
      old_app="$BUNDLE_DIR/.jarvis-old-$$" app_ready=swapped
      mv "$fresh_app/JARVIS.app" "$old_app"
    elif [ -e "$bundle" ]; then            # (a disk that cannot do that)
      old_app="$BUNDLE_DIR/.jarvis-old-$$"
      if ! mv "$bundle" "$old_app"; then say "The JARVIS.app that is there could not be replaced, so it is kept."; old_app="" app_ready=there; fi
    fi
    if [ "$app_ready" != there ]; then
      [ "$app_ready" = swapped ] || mv "$fresh_app/JARVIS.app" "$bundle"
      touch "$bundle"                                 # (so Finder and the Dock show the new icon at once)
      lsregister=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
      [ -x "$lsregister" ] && "$lsregister" -f "$bundle" >/dev/null 2>&1 || true
      say "JARVIS.app shows JARVIS in a window of its own."
    fi
  elif [ -z "$app_ready" ]; then
    if [ "$upgrade" = 1 ] && [ -d "$bundle" ]; then old_app="$BUNDLE_DIR/.jarvis-old-$$"; cp -pR "$bundle" "$old_app"; fi
    plain_app
  fi
  printf '%s\n' "$bundle" > "$INSTALL_DIR/.app-bundle"
  say "Made $bundle"
fi

# ----------------------------------------------------------------------------------------------- start at login
# As on Windows: only when its owner turns it on (--login, or "Start JARVIS at login" in the icon's menu, jcc/autostart.py,
# which writes the same file). JARVIS then starts in the background, without a window, so the menu-bar icon and the
# shortcuts are there at once ("Hey JARVIS" listens once a JARVIS window is open). It is started through JARVIS.app, so what macOS allows JARVIS (the microphone,
# Accessibility) is the same either way. It takes effect from the next login.
agent="$HOME/Library/LaunchAgents/local.jarvis.background.plist"
want_login=0
if [ "$LOGIN" = yes ]; then want_login=1
elif [ "$LOGIN" = ask ] && [ -f "$agent" ]; then want_login=1          # turned on earlier: kept
fi
if [ "$want_login" = 1 ]; then
  mkdir -p "$HOME/Library/LaunchAgents"
  if [ "$MAKE_APP" = 1 ]; then
    start_with=(/usr/bin/open -g -j -a "$bundle" --args --background)
  else
    start_with=("$(head -n 1 "$INSTALL_DIR/.python")" -m jcc.desktop --background)
  fi
  # Written by Python's own plistlib, so any folder name is written correctly.
  "$PY" - "$agent" "$INSTALL_DIR" "${start_with[@]}" <<'AGENT'
import plistlib, sys
path, folder, argv = sys.argv[1], sys.argv[2], sys.argv[3:]
with open(path, "wb") as out:
    plistlib.dump({"Label": "local.jarvis.background", "ProgramArguments": argv, "WorkingDirectory": folder,
                   "RunAtLoad": True, "KeepAlive": False, "ProcessType": "Interactive"}, out)
AGENT
  printf '%s\n' "$agent" > "$INSTALL_DIR/.login-agent"
  say "JARVIS will start in the background when you log in."
elif [ -f "$agent" ] && [ "$LOGIN" = no ]; then
  launchctl bootout "gui/$(id -u)" "$agent" >/dev/null 2>&1 || true
  rm -f "$agent" "$INSTALL_DIR/.login-agent"
  say "JARVIS will no longer start when you log in."
fi

# ------------------------------------------------------------------------------------------------------- Obsidian
# Only when asked for: JARVIS shows and changes your notes itself.
if [ "$OBSIDIAN" = yes ]; then
  if command -v brew >/dev/null 2>&1; then
    brew install --cask obsidian || say "Homebrew could not install Obsidian; get it from https://obsidian.md/download"
  else
    say "Homebrew is not installed, so the Obsidian download page is opening instead."
    open "https://obsidian.md/download" || true
  fi
fi

installed=1                                           # (nothing to take back from here on)
tell "at 95"
say ""
say "JARVIS is installed."
say "  App:          $INSTALL_DIR"
[ "$MAKE_APP" = 1 ] && say "  Open it:      $BUNDLE_DIR/JARVIS.app"
say "  Uninstaller:  $INSTALL_DIR/uninstall.sh"
say "  Or run:       cd \"$INSTALL_DIR\" && \"$PY\" -m jcc.desktop"
say ""
say "The first time JARVIS presses a button in another app, looks at the screen or listens, macOS asks you to allow it."
say "You can also switch these on beforehand: System Settings, Privacy & Security, then Accessibility, Screen & System"
say "Audio Recording, and Microphone. JARVIS's Connections page shows which are allowed."
if [ "$QUIET" = 0 ] && [ "$MAKE_APP" = 1 ]; then
  say ""
  if ask_yes "Open JARVIS now?" y; then open "$bundle" || true; fi
elif [ "$MAKE_APP" = 1 ] && { [ "$OPEN_AFTER" = 1 ] || [ "$stopped" = 1 ]; }; then
  tell "now Opening JARVIS"
  open "$bundle" || true
fi
if [ "$wake_later" = 1 ]; then
  # On its own from here: JARVIS is open already, and finds the packages in .venv when they are there (jcc/wakeword.py).
  mkdir -p "$HOME/Library/Logs/JARVIS"
  (
    trap '' HUP
    set +e
    cd "$INSTALL_DIR" || exit
    # The model comes last: JARVIS uses none of it until all of it is there.
    "$PY" -m venv "$venv" && "$venv/bin/python" -m pip install --quiet --disable-pip-version-check numpy onnxruntime &&
      "$venv/bin/python" scripts/get_wake_word.py && echo '"Hey JARVIS" is ready.'
  ) </dev/null >"$HOME/Library/Logs/JARVIS/hey-jarvis.log" 2>&1 &
fi
exit 0
