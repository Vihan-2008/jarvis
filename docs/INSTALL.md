# Installing JARVIS

JARVIS runs on your own computer. The installers bring everything it needs, its own Python included, so nothing else
has to be installed first and nothing else on your computer changes. Your notes are kept in an ordinary folder that
you own.

The packages are on the project's GitHub **Releases** page:

| File | For |
|---|---|
| `JARVIS-Setup.exe` | Windows: open it. It installs, asks nothing, and opens JARVIS. |
| `JARVIS-windows.zip` | Windows, if you prefer a zip: unpack it and run `install.ps1`. |
| `JARVIS.dmg` or `JARVIS-mac.zip` | Mac: open it and double-click **Install JARVIS**. It asks nothing, and opens JARVIS. |

(From version 0.1.5. Earlier installers needed Python 3.11 or newer on the computer already, and the Mac one ran in Terminal.)

## Your first command

When JARVIS opens, type `open calculator` and press Enter: the Calculator opens. JARVIS does that by itself, with no
AI account. The first time, JARVIS asks for the rest one thing at a time, and any of it can be skipped: which AI answers
you, whether to turn on the microphone and "Hey JARVIS", and on a Mac whether it may press buttons for you. The sign-in
page opens in your browser and JARVIS carries on by itself when you are done. Type `/setup` to see it again.

## The installers are not code-signed

The project does not pay for code-signing certificates, so your computer will warn you the first time:

- **Windows SmartScreen** says "Windows protected your PC". Click **More info**, then **Run anyway**.
- **macOS Gatekeeper** says "Install JARVIS" cannot be opened. Click **Done**, open **System Settings > Privacy &
  Security**, click **Open Anyway** beside "Install JARVIS" and confirm; it then opens. (On macOS 14 or older,
  Control-click **Install JARVIS** and choose **Open**.)

If you would rather not, read the scripts first (they are plain text) or run JARVIS from source (below): nothing is
downloaded as a program, so there is nothing to warn about.

## Windows

1. Open `JARVIS-Setup.exe`. It needs no administrator rights and asks nothing: it checks there is room, unpacks
   JARVIS's own Python, puts the app in `%LOCALAPPDATA%\Programs\JARVIS`, makes your notes vault,
   adds JARVIS to the Desktop and the Start menu, and
   opens it. A JARVIS that is already running is closed first and opened again. JARVIS does not start when you sign
   in unless you turn that on: right-click its tray icon and tick **Start JARVIS at sign-in**. **Quit JARVIS** in
   the same menu closes all of it. Updates and running Setup again keep your choice.
2. Type `open calculator` and press Enter.

To choose places yourself, or to install without the window, unpack `JARVIS-windows.zip` and run:

```
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Quiet -Vault "D:\Notes\JARVIS"
```

Other options: `-InstallDir`, `-ShortcutDir`, `-NoShortcuts`, `-InstallObsidian` / `-NoObsidian`, `-Autostart`
(start JARVIS's background part when you sign in), `-Python` (a particular `python.exe` instead of JARVIS's own).

## Mac

1. Open `JARVIS.dmg` (or unpack `JARVIS-mac.zip`), double-click **Install JARVIS** (see the
   Gatekeeper note above). It asks nothing, shows how far it is, and opens JARVIS. No Terminal window opens. Everything it installs is inside it: JARVIS's own Python for
   both kinds of Mac, the app, and "Hey JARVIS" (two Python packages, numpy and onnxruntime, about 60 MB, kept in a
   Python environment of JARVIS's own inside the install folder, and the wake word's small model, 4 MB, fetched from
   its makers and checked; they allow non-commercial use). If that download fails, JARVIS is installed anyway.
2. JARVIS opens by itself. Type `open calculator` and press Enter. Next time, open **JARVIS** from the
   Applications folder (or Launchpad, or Spotlight).
3. The first time JARVIS presses a button in another app, looks at the screen or listens, macOS asks you to allow it.
   You can switch these on beforehand under System Settings, Privacy & Security: **Accessibility**, **Screen & System
   Audio Recording** and **Microphone**. JARVIS's setup and its Connections page show which are
   allowed, with **Check again**.

Or, in Terminal, from the unpacked package: `bash "Install JARVIS.app/Contents/Resources/jarvis-app/install.sh" --quiet`.
Other options: `--install-dir`, `--vault`, `--no-app`, `--install-obsidian` / `--no-obsidian`, `--wake-word` /
`--no-wake-word`, `--login` / `--no-login`, `--open`, `--python`.

JARVIS starts when you open it, not when you log in, unless you turn that on: tick **Start JARVIS at login** in the menu
of its icon in the menu bar. The menu-bar icon and the shortcuts then work without opening it first. **Quit JARVIS** in the
same menu ends all of it. "Hey JARVIS" listens only while a JARVIS window is open.

JARVIS has a window of its own on macOS 13 or newer; on macOS 12 it opens in a window of Chrome, Edge or Brave.
**Coming from version 1.0:** JARVIS.app is a new program to macOS, so it may ask once more for what you had allowed.

The installer also puts in three small programs: one tells the Mac's own sound from your voice, one is the icon
in the menu bar and the shortcuts that work from any app (Control+Option with J, T, C, D or Delete), and one draws the
rings and notes on the screen. Each is built on your
Mac when Apple's command line tools are installed; otherwise the ready-built one from the download is used.

**The Mac installer is new.** For every change, GitHub's real Mac builds the package, opens Install JARVIS,
waits for it to open JARVIS (it answers, and its menu-bar icon runs), gives it the first command
(`open calculator`, checked by `scripts/first_command_check.py`), updates the released version to the new one, and uninstalls it. Not tried there: Finder's
double-click and Gatekeeper's warning, and macOS's own permission questions. If it fails, please open an issue with
what it said (**Open the report** in its window shows it), and meanwhile run JARVIS from source.

## What the installer does

- Unpacks JARVIS's own Python (python-build-standalone 3.12, checked against its fingerprint when the package was
  built) into the app's folder. With `-Python` / `--python` it uses the one you name instead.
- Copies the app into its own folder (`%LOCALAPPDATA%\Programs\JARVIS` on Windows, `~/Applications/JARVIS` on a Mac).
- Sets up your notes vault, a folder beside JARVIS's data (or the one you name): the folders and starter notes JARVIS uses, and a `Start here.md` that explains them. An
  existing folder is never emptied and an existing note is never overwritten.
- If you named a folder for the vault, saves where it is in the app's `config/local.toml`.
- Makes a **JARVIS** shortcut (Windows: Desktop and Start menu) or `JARVIS.app` (Mac).
- Leaves an uninstaller in the app's folder.

Running it again upgrades JARVIS in place. Your `config/local.toml` and any other file you put in the app folder are
kept.

## What it does not do

- It does not ask for administrator rights, change system settings or install anything without asking.
- It does not install Obsidian, and JARVIS does not need it: type `/notes` to read, search and change your notes. If you
  have an Obsidian vault, **Import from Obsidian** there copies its notes into JARVIS's (private ones are left out, and
  your vault is not changed), or JARVIS can keep its notes in your Obsidian vault instead.
- It does not ask for, or store, any keys or passwords. You add keys later in the app; they are kept in the system's
  own key store (Windows Credential Manager or the macOS Keychain), never in a file.

## Where things are kept

(Installed before version 1.3? Your notes stay in `Documents\JARVIS Vault` until you move them in **Settings, Chats &
memory**.)

| What | Windows | Mac |
|---|---|---|
| The app | `%LOCALAPPDATA%\Programs\JARVIS` | `~/Applications/JARVIS` |
| Your settings | `config\local.toml` in the app folder | `config/local.toml` in the app folder |
| Your notes (vault) | `%LOCALAPPDATA%\JarvisCommand-notes`, or where you chose | `~/Library/Application Support/JarvisCommand-notes`, or where you chose |
| The app's data (chats, sessions, settings) | `%LOCALAPPDATA%\JarvisCommand` | `~/Library/Application Support/JarvisCommand` |
| Keys | Windows Credential Manager | Keychain |

## Uninstalling

In JARVIS: **Settings > Advanced > Uninstall JARVIS**. It asks whether to delete your settings and chats, and your
notes, too (whatever you tick goes to the Recycle Bin or the Trash, so it can be put back), then removes the app, its
shortcuts and its start at sign-in, and closes JARVIS. On Windows, **Settings > Apps > JARVIS > Uninstall** does the
same and asks the same questions.

From a terminal:

- Windows: `powershell -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Programs\JARVIS\uninstall.ps1"`
  (add `-Quiet`, `-DeleteData`, `-DeleteNotes` to answer ahead)
- Mac: `bash ~/Applications/JARVIS/uninstall.sh` (add `--quiet`, `--delete-data`, `--delete-notes`)

Your keys stay in Windows Credential Manager or the Keychain; remove them there if you want them gone.

## Running from source

```
git clone <this repository>
cd <the clone>
python -m jcc.firstrun          # sets up your notes vault; add --vault PATH to choose where
python -m jcc.desktop           # opens JARVIS
```

(On a Mac or Linux, use `python3`.) On Windows, `scripts\install-desktop.ps1` adds Desktop and Start menu shortcuts
for the clone, and `scripts\install-autostart.ps1` starts JARVIS's background part at sign-in.

## Building the packages

```
python installer/windows/build.py     # dist/JARVIS-Setup.exe and dist/JARVIS-windows.zip (Setup.exe on Windows only)
python installer/mac/build.py         # dist/JARVIS-mac.zip (any system)
bash installer/mac/build_dmg.sh       # dist/JARVIS.dmg (macOS only)
python installer/windows/test_install.py   # builds, installs, upgrades and uninstalls in a temporary folder
```

The version comes from the `VERSION` file. Pushing a tag `v<VERSION>` makes the release workflow build all four
packages and attach them to that tag's GitHub release.

## Updates

From version 0.1.4 on, JARVIS keeps itself up to date (Settings, Updates):

- **Automatically** (the usual setting): every ten minutes JARVIS asks GitHub, where its releases are published, which version
  is the newest. Nothing about you is sent. A newer version is fetched in the background and installed the next time
  JARVIS starts, or at once with **Install and restart**.
- **Tell me, and I choose when**: JARVIS says a version is out and installs it when you press Install.
- **Never look for updates.**

An update takes about a minute. A small window says so, and JARVIS opens again by itself.

What makes it safe:

- Every release carries a list of its packages with their fingerprints, signed with a private key that never leaves its
  maker's computer. JARVIS has the matching public key built in, and installs a package only when the list's signature
  checks out and the download matches its fingerprint exactly. Someone who took over the GitHub account or the download
  could not make such a signature, so every copy of JARVIS would refuse a package they changed afterwards. Before signing,
  the maker's computer compares the packages with the reviewed code. The parts compiled on GitHub's computers cannot be
  compared that way, and neither can `JARVIS.dmg` when the maker's computer is not a Mac, because it cannot be opened
  there. The maker confirms the fingerprint of each of these. Unless the maker has that fingerprint from a build of their
  own, these parts still depend on GitHub's build: one that was changed there before signing would be signed too.
- Installing runs the same installer you used, quietly, as an upgrade: your settings (`config/local.toml`), notes,
  chats, keys and choices (starting at sign-in, "Hey JARVIS") are kept, and files of your own in the app's folder are
  never touched.
- A copy of the app as it was is kept first (the last three are kept). If the installer fails, or the new version does
  not answer within two minutes, the copy is put back and the version you had starts again. That version is then not
  tried again by itself.
- No update is installed while a coding job is running.
- What happened is written to `update.log` in JARVIS's data folder, and Settings, Updates says it in a sentence.

Versions before 0.1.4 cannot update themselves: install 0.1.4 once over them (your settings are kept), and from then on
updates come by themselves. A copy of JARVIS run from its source code (a git checkout) is updated with git, and Linux
has no ready-made package, so neither is updated this way.

For the maker: every release also brings the website (the `website` folder) up to date with what that version does: its
features, its setup steps and its pictures. Add the version to the top of `website/releases.json`, then run
`python scripts/site_release.py` (with `--check` it says whether that is still to be done). It goes live when it is pushed to main; look at it there afterwards.

For the maker: after the release workflow has built a version's packages,
`python scripts/sign_release.py vX.Y.Z --commit COMMIT` (on the computer that holds the signing key, in a clean copy of
the code at that commit) compares the packages with it and adds the signed list to the release. Until it has, copies of
JARVIS show the version but do not install it.

- `--commit COMMIT` names the commit you reviewed, all 40 characters. The project's files, the Python and the window
  program in the packages must be the ones of that commit; apart from the parts below, anything else is refused.
- `--accept FINGERPRINT` confirms one part that cannot be compared with the commit. The first run lists these parts with
  their SHA-256 and signs nothing; run it again with one `--accept` for each. They are the programs compiled on GitHub's
  computers and a few files made there (icons, the picture behind the disk image's window, the app's seal), and
  `JARVIS-Setup.exe` as a whole. The window program's `JARVIS.exe` and its Mac icon are listed too when they come out
  differently on your computer.
- On Windows or Linux `JARVIS.dmg` cannot be opened. Nothing in it is compared, and it is listed as a whole too. On a Mac
  it is opened and compared like the others.

`--accept` checks nothing by itself. The list is computed from GitHub's own files, so it cannot vouch for them. A
fingerprint from your own build of the same commit (see "Building the packages") can, but the same file built twice may
still differ, and then it does not help. Without one, confirming a part means trusting GitHub's build for it.

Keep a copy of the signing key (`python scripts/sign_release.py --export-key`) somewhere
safe, such as a password manager: without it no further release can be signed, and every copy would need to be
installed again by hand with a new key.
