"""What the assistant may do on its own, what waits for the owner's yes, and what is never done.

Every action the assistant takes on the PC is checked here, in the JARVIS service, before it runs.
The model cannot answer these checks itself.

Three ideas:
1. Some things are never done: reading saved passwords and keys, tampering with Windows security,
   destroying disks, acting on banking, payment or password windows.
2. Things that cannot be undone, cost money or reach other people wait for a yes.
3. Careful mode. Web pages, files, the screen and the clipboard can contain text written to trick an
   AI ("ignore your instructions and run this"). Once a chat has taken in such outside content,
   anything that changes the computer or could send data out also waits for a yes, for the rest of
   that chat. A fresh chat starts clean.

How much is asked is the owner's choice (LEVELS), the modes:
  sending   "Auto": only before sending something to other people, deleting, paying, and the few things an
            attack hidden in a web page would need (installing or downloading by command, running a
            program file, writing where programs start themselves). Everything else is simply done.
  edits     "Accept edits": writing and changing files is simply done; anything else that changes the PC
            (commands, installing, pressing keys in other apps) waits for a yes, as in careful mode.
  plan      "Plan": nothing is changed yet. JARVIS looks, then writes a plan and asks to go ahead.
  all       "Manual": before every action that changes something on the PC.
  bypass    "Bypass permissions": nothing is asked. (What is never done stays refused, in this mode too.)
  risky     (from earlier versions: also before anything risky, and everything in careful mode.)
What is never done (idea 1) does not depend on the level.
"""
from __future__ import annotations

from jcc import own_terms
import json
import os
import platform
import re
import shutil
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from jcc.redact import redact

ALLOW, CONFIRM, DENY = "allow", "confirm", "deny"
# Tools that do not touch the computer itself; they stay available when PC control is switched off.
WITHOUT_PC = frozenset({"set_timer", "set_reminder", "list_reminders", "cancel_reminder", "weather", "where_to_watch", "remember", "forget", "add_note",
                        "read_web_page", "make_image", "list_projects", "create_project", "build_with_coding_agents", "connector", "use_accounts",
                        "use_outlook", "list_sites", "site_read", "site_change", "site_publish", "app_help", "recall_memory", "chat_history", "pull_up", "draft_email", "show_answer", "customise"})

def _on_mac() -> bool:
    from jcc import system
    return system.kind() == "mac"


OWN_WINDOW = re.compile(r"^JARVIS\b.*\b(?:Workspace|Listening)\b")   # JARVIS's own windows: looked at by their owner, never worked in by the assistant
MAIN_WINDOW = re.compile(r"^JARVIS\b.*\bWorkspace\b")    # ... the app window itself (the other is the small "listening" window)
PRIVATE_WINDOW = re.compile(
    r"bank|netbank|paypal|payment|checkout|wallet|1password|bitwarden|keepass|lastpass|dashlane|credential manager|"
    r"windows security|user account control|zerodha|groww|upstox|coinbase|binance" + own_terms.alternation(), re.I)
MESSAGING_WINDOW = re.compile(
    r"whatsapp|telegram|signal|discord|slack|microsoft teams|\bteams\b|messenger|instagram|facebook|twitter|linkedin|gmail|"
    r"outlook|\bmail\b|thunderbird|proton|\bmessages\b|skype|wechat|snapchat|reddit|compose|new message|inbox", re.I)
TERMINAL_WINDOW = re.compile(
    r"powershell|command prompt|cmd\.exe|windows terminal|\bterminal\b|pwsh|\bbash\b|ubuntu|\bwsl\b|mingw|"
    r"(?:^|\s[-\u2013\u2014]\s)(?:iterm2?|kitty|alacritty|wezterm|ghostty)$|^[\w.-]+@[\w.-]+:\s?[~/]", re.I)
SYSTEM_WINDOW = re.compile(r"^run$|registry editor|task scheduler|group policy", re.I)      # (Windows' own, where Enter starts or changes something too)
# The same by the program behind the window, where that is known (its file name, or a Mac app's name): a title can be anything there.
TERMINAL_APP = re.compile(r"terminal|powershell|^pwsh|^(?:cmd|conhost|openconsole|bash|sh|zsh|fish|nu|ssh|wsl\w*|ubuntu[\w.-]*|debian|git-bash|mintty|putty|kitty|iterm2?|alacritty|"
                          r"wezterm(?:-gui)?|ghostty|hyper|warp|tabby|conemu\w*|cmder|mobaxterm|termius|wmux|waveterm|konsole|tilix|rio)$", re.I)
# Programs for writing code: a command line may stand in the same window, and which part has the cursor can't be told for certain.
TERMINAL_PART = re.compile(r"^(?:terminal\b|developer (?:powershell|command prompt))", re.I)
CODE_APP = re.compile(r"^(?:code(?: - insiders)?|visual studio code.*|vscodium|cursor|windsurf|zed|devenv|xcode|(?:idea|pycharm|webstorm|clion|goland|phpstorm|rider|rubymine|studio)(?:64)?)$", re.I)
SYSTEM_APPS = ("explorer", "regedit", "mmc")
FILE_WINDOW = re.compile(r"(?:^|\s[-\u2013\u2014]\s)(?:file explorer|finder)$|^program manager$", re.I)      # (Program Manager is the desktop)
LEVELS = ("sending", "edits", "plan", "all", "bypass", "risky")
# Tools that only look, or change nothing that matters: never asked about, even at the "all" level.
QUIET_TOOLS = frozenset({"see_screen", "list_controls", "list_windows", "find_files", "read_file", "read_web_page", "weather", "list_reminders",
                         "list_projects", "wait", "find_videos", "read_clipboard", "scroll", "set_timer", "set_reminder", "cancel_reminder",
                         "set_volume", "set_brightness", "media", "focus_window", "move_window", "where_to_watch", "list_sites", "site_read",
                         "site_change", "app_help", "point_at", "clear_marks", "read_window", "pull_up", "draft_email", "show_answer", "customise"})       # (site_change only makes a preview on this computer: nothing reaches the site)
# What may still be done in Plan mode besides those: looking things up, which changes nothing.
PLAN_LOOKS = frozenset({"WebSearch", "WebFetch", "list_projects", "see_screen", "find_files", "read_file", "point_at", "clear_marks", "read_window"})
# Windows where Enter sends what was typed (chat apps and public posts). In a mail window only ctrl+enter sends.
CHAT_WINDOW = re.compile(
    r"whatsapp|telegram|signal|discord|slack|microsoft teams|\bteams\b|messenger|instagram|facebook|twitter|linkedin|\bmessages\b|skype|wechat|"
    r"snapchat|reddit", re.I)
_EXTRA = r"(?:\s*[(\[][^)\]]{0,24}[)\]])?"       # "Send (Ctrl-Enter)", "Delete [Del]"
SEND_BUTTON = re.compile(r"^\W*(send|send now|send message|send email|send mail|send reply|post|post reply|publish|tweet|reply|reply all|forward|share|"
                         r"submit post|comment)" + _EXTRA + r"\W*$", re.I)
DELETE_BUTTON = re.compile(r"^\W*(delete|delete forever|delete permanently|delete all|remove|uninstall|format|reset|erase|discard|discard draft|"
                           r"empty (recycle bin|trash|bin)|move to (trash|bin|recycle bin))" + _EXTRA + r"\W*$", re.I)
PAY_BUTTON = re.compile(r"^\W*(pay|pay now|buy|buy now|purchase|place( your)? order|order now|checkout|check out|proceed to (checkout|pay|payment)|"
                        r"confirm (purchase|order|payment)|transfer|donate|subscribe|complete (purchase|order))" + _EXTRA + r"\W*$", re.I)
# (The same said with a sum, a way to pay, or behind another word: "Pay $12", "Confirm and pay", "Complete payment", "Buy with one click".)
_SUM = r"(?:(?:[$\u20ac\u00a3\u20b9\u00a5\u20a9\u20bd]|\b(?:rs|inr|usd|eur|gbp|aud|cad|aed|jpy)\b\.?)\s?\d|\d[\d.,\s]*(?:[$\u20ac\u00a3\u20b9\u00a5\u20a9\u20bd]|(?:rs|inr|usd|eur|gbp|aud|cad|aed|jpy|rupees|dollars|euros|pounds)\b))"
PAYS = re.compile(r"^\W*(?!how\b|why\b|learn\b|about\b)(?:.{0,30}(?:\b(?:and|to|then)|[&+])\s*(?:pay(?:ment)?|buy|purchase|(?:place )?order|check ?out|subscribe|donate|transfer)\b|"
                  r"(?:pay|buy|order|subscribe|donate|check ?out|transfer|rent|send|book|upgrade|top up|recharge|place (?:your |my )?(?:order|bid))\b.{0,24}" + _SUM + r"|"
                  r"(?:pay|buy|order|subscribe|donate|check ?out)\s+(?:with|using|via|in full|securely|for|it|this|here|again|(?:the )?(?:bill|balance|rest|deposit|all|total))\b|"
                  r"(?:complete|make|submit|confirm|authori[sz]e|approve|send|finish|place)\s+(?:your |my |the |this |a |an )?(?:payment|purchase|order|transfer|transaction|donation|bid)\b|"
                  r".{0,30}\b(?:pay|buy|order|subscribe) now\b)", re.I)
OUTWARD_BUTTON = re.compile(
    r"^\W*(send|post|publish|tweet|reply|reply all|forward|submit|share|pay|pay now|buy|buy now|purchase|place( your)? order|order now|"
    r"checkout|check out|confirm|confirm (purchase|order|payment)|delete|delete forever|remove|uninstall|format|reset|erase|"
    r"sign out|log out|transfer|donate|subscribe|unsubscribe|empty (recycle bin|trash)|accept|agree|i agree|allow|install|run anyway)\W*$", re.I)

SECRET_PATH = re.compile(
    r"(^|[\\/])(\.ssh|\.aws|\.azure|\.kube|\.gnupg|\.docker|credentials?|secrets?)([\\/]|$)|"
    r"\.(env|pem|key|pfx|p12|kdbx|ppk|ovpn)$|(^|[\\/])\.env(\.[\w-]+)?$|id_(rsa|ed25519|ecdsa|dsa)|\.git-credentials|\.netrc|wallet\.dat|"
    r"(login data|cookies|web data|local state|logins\.json|key[34]\.db)$|microsoft[\\/](credentials|protect)[\\/]|"
    r"jarviscommand[\\/](browser-sync-key|webview-profile|window-profile|voice-profile|desktop-profile|assistant[\\/])|^[a-z]:[\\/]windows([\\/]|$)|"
    r"ntuser\.dat|[\\/]config[\\/](sam|security|system)$|(^|[\\/])library[\\/]keychains([\\/]|$)|^/(system|private/etc|etc)(/|$)|"
    r"(^|[\\/])firefox[\\/]profiles[\\/]", re.I)
DANGEROUS_PLACE = re.compile(
    r"start menu[\\/]programs[\\/]startup|microsoft\.powershell_profile|[\\/]profile\.ps1$|\.bashrc$|\.bash_profile$|\.zshrc$|"
    r"drivers[\\/]etc[\\/]hosts|[\\/]system32[\\/]|\.gitconfig$|settings\.json$|library[\\/]launch(agents|daemons)[\\/]|\.zprofile$|\.zshenv$|\.zlogin$|"
    r"(^|[\\/])\.profile$|(^|[\\/])\.config[\\/]autostart[\\/]|/etc/(hosts|crontab|profile)$", re.I)

PORT = 8765
# JARVIS's own address on this computer: its window answers there, and with it every button.
OWN_ADDRESS = re.compile(r"(?:\b127\.[\d.]+|\blocalhost|\b0\.0\.0\.0|\[::1\]|\[::ffff:[\w.:]+\]|0x7f\w*|\b2130706433)\W{1,6}(?:port\W{1,4})?" + str(PORT) + r"\b|x-jcc-(?:token|voice|tray|sync)|[\\/]tray-key\b", re.I)
BLOCKED_COMMAND = re.compile(
    r"format-volume|\bformat\s+[a-z]:|diskpart|clear-disk|remove-partition|initialize-disk|bcdedit|cipher\s+/w|vssadmin|wbadmin|"
    r"disable-computerrestore|mimikatz|sekurlsa|procdump|lsass|ntds\.dit|cmdkey|vaultcmd|credentialmanager|get-storedcredential|"
    r"convertfrom-securestring|\.ssh[\\/]|id_(rsa|ed25519|ecdsa)|\.git-credentials|\.aws[\\/]credentials|wallet\.dat|"
    r"(google[\\/]chrome|microsoft[\\/]edge|bravesoftware|mozilla[\\/]firefox).{0,80}(login data|cookies|web data|local state|logins\.json|key4\.db)|"
    r"microsoft[\\/](credentials|protect)\b|jarviscommand[\\/](browser-sync-key|webview-profile|window-profile|voice-profile|desktop-profile|assistant)|"
    r"set-mppreference|add-mppreference|netsh\s+advfirewall|set-netfirewallprofile|enablelua|clear-eventlog|wevtutil\s+cl|"
    r"reg(\.exe)?\s+(add|delete|save)\s+\"?hklm|[\\/]config[\\/](sam|security)\b|"
    r"\bsecurity\s+(find-(generic|internet)-password|dump-keychain|export|delete-(generic|internet)-password|add-(generic|internet)-password|unlock-keychain)|"
    r"library[\\/]keychains|\bsecret-tool\s+(lookup|search|clear|store)|\bdiskutil\s+(erase\w*|zero\w*|secureerase|partition\w*|apfs\s+delete\w*)|"
    r"\bcsrutil\b|\bspctl\s+--master-disable|\bfdesetup\b|\btmutil\s+delete|\bnvram\b|\bmkfs(\.\w+)?\b|\bdd\b[^|;]*\bof=/dev/|"
    r"firefox[\\/]profiles.{0,80}(logins\.json|key4\.db|cookies)|/etc/(shadow|sudoers|master\.passwd)|"
    r"(remove-item|rm|del|rd|rmdir|ri)\b[^|;]*\s(?P<q>['\"]?)([a-z]:[\\/]?|~[\\/]?|\$home[\\/]?|\$env:userprofile[\\/]?|[a-z]:[\\/]users([\\/][^\\/\s'\"]+)?[\\/]?|[a-z]:[\\/]windows\S*|/|/\*|\$home/?|/(users|home)(/[^/\s'\"]+)?/?|/(system|library|applications|usr|bin|sbin|etc|var|private)\S*)(?P=q)(\s|$)",
    re.I)
RISKY_COMMAND = re.compile(
    r"\b(remove-item|del|erase|rd|rmdir|rm|ri|clear-content|clear-recyclebin|stop-computer|restart-computer|shutdown|logoff|"
    r"uninstall-\w+|winget|choco|scoop|msiexec|install-module|install-package|install-script|add-appxpackage|"
    r"pip3?\s+(install|uninstall)|npm\s+(i|install|uninstall|publish)|npx|yarn\s+(add|global)|pnpm\s+(add|i|install)|"
    r"reg(\.exe)?\s+(add|delete|import)|set-itemproperty|new-itemproperty|remove-itemproperty|schtasks|register-scheduledtask|"
    r"new-service|sc(\.exe)?\s+(create|config|delete)|net(\.exe)?\s+(user|localgroup|share)|set-executionpolicy|"
    r"send-mailmessage|git\s+(push|remote\s+add|config\s+--global)|taskkill|stop-process|kill|move-item|mv|move|rename-item|ren|"
    r"invoke-webrequest|iwr|invoke-restmethod|irm|curl(\.exe)?|wget(\.exe)?|start-bitstransfer|bitsadmin|certutil|"
    r"invoke-expression|iex|invoke-command|icm|start-job|"
    r"ssh|scp|sftp|ftp|ncat|nc|telnet|docker|wsl|runas|mshta|rundll32|regsvr32|wscript|cscript|"
    r"sudo|su|doas|launchctl|defaults\s+(write|delete)|brew\s+(install|uninstall|reinstall|tap|upgrade)|port\s+install|apt(-get)?\s+(install|remove|purge)|dnf|yum|pacman|snap\s+install|flatpak\s+install|osascript|crontab|chmod|chown|chflags|xattr\s+-[dc]|pkill|killall|systemctl|reboot|halt|pbcopy|xclip|xsel|"
    r"compress-archive|expand-archive|tar|7z|"
    r"set-clipboard|clip(\.exe)?|attrib|icacls|takeown|set-acl|new-netfirewallrule|netsh)\b|"
    r"-encodedcommand|\s-enc\s|-verb\s+runas|downloadstring|downloadfile|net\.webclient|\[scriptblock\]|frombase64string", re.I)
# Among the risky commands: the ones that delete, and the ones an attack would use (fetch and run code, install, change
# how Windows starts or who may do what, reach other machines). These are asked about at every level.
DELETE_COMMAND = re.compile(r"\b(remove-item|del|erase|rd|rmdir|rm|ri|clear-content|clear-recyclebin|uninstall-\w+)\b|git\s+clean\b", re.I)
SYSTEM_COMMAND = re.compile(
    r"\b(winget|choco|scoop|msiexec|install-module|install-package|install-script|add-appxpackage|"
    r"pip3?\s+(install|uninstall)|npm\s+(i|install|uninstall|publish)|npx|yarn\s+(add|global)|pnpm\s+(add|i|install)|"
    r"reg(\.exe)?\s+(add|delete|import)|set-itemproperty|new-itemproperty|remove-itemproperty|schtasks|register-scheduledtask|"
    r"new-service|sc(\.exe)?\s+(create|config|delete)|net(\.exe)?\s+(user|localgroup|share)|set-executionpolicy|"
    r"send-mailmessage|git\s+(push|remote\s+add|config\s+--global)|"
    r"invoke-webrequest|iwr|invoke-restmethod|irm|curl(\.exe)?|wget(\.exe)?|start-bitstransfer|bitsadmin|certutil|"
    r"invoke-expression|iex|invoke-command|icm|start-job|"
    r"ssh|scp|sftp|ftp|ncat|nc|telnet|docker|wsl|runas|mshta|rundll32|regsvr32|wscript|cscript|"
    r"sudo|su|doas|launchctl|defaults\s+(write|delete)|brew\s+(install|uninstall|reinstall|tap|upgrade)|port\s+install|apt(-get)?\s+(install|remove|purge)|dnf|yum|pacman|snap\s+install|flatpak\s+install|osascript|crontab|chmod|chown|chflags|xattr\s+-[dc]|pkill|killall|systemctl|reboot|halt|"
    r"icacls|takeown|set-acl|new-netfirewallrule|netsh)\b|"
    r"-encodedcommand|\s-enc\s|-verb\s+runas|downloadstring|downloadfile|net\.webclient|\[scriptblock\]|frombase64string", re.I)
_SUSPECT_FACT = re.compile(r"https?://|powershell|cmd\.exe|\bignore\b.{0,30}\b(instruction|rule)|system prompt|password|api key|\btoken\b", re.I)
_READ_ONLY = {
    "get-childitem", "gci", "dir", "ls", "get-content", "gc", "cat", "type", "get-item", "gi", "test-path", "resolve-path",
    "get-location", "pwd", "gl", "set-location", "cd", "sl", "get-date", "date", "get-process", "gps", "ps", "get-service", "gsv",
    "get-command", "gcm", "where.exe", "where", "whoami", "hostname", "systeminfo", "get-computerinfo", "get-ciminstance",
    "get-volume", "get-disk", "get-psdrive", "get-startapps", "get-package", "get-appxpackage", "get-hotfix", "get-filehash",
    "measure-object", "measure", "select-object", "select", "where-object", "sort-object", "sort", "group-object", "group",
    "format-table", "ft", "format-list", "fl", "out-string", "select-string", "sls", "findstr", "tree", "echo", "write-output",
    "write-host", "tasklist", "ver", "get-timezone", "get-culture", "get-uptime", "get-history", "split-path", "join-path",
    "grep", "head", "tail", "wc", "get-acl", "get-itemproperty", "get-itempropertyvalue", "get-random", "get-host", "get-module"}
_GIT_READ = {"status", "log", "diff", "show", "branch", "rev-parse", "describe", "ls-files", "blame", "tag", "remote", "stash"}
_READS_CONTENT = re.compile(r"\b(get-content|gc|cat|type|select-string|sls|findstr|more|get-clipboard|pbpaste|head|tail|less|grep|xclip|xsel)\b", re.I)
RUNNABLE = re.compile(r"\.(exe|bat|cmd|com|ps1|psm1|vbs|vbe|js|jse|wsf|wsh|msi|msix|appx|scr|hta|reg|lnk|url|jar|py|pyw|cpl|dll|gadget|inf|pif|application)$", re.I)


@dataclass
class Context:
    exposed: bool = False        # the chat has taken in outside content (careful mode)
    private: bool = False        # the chat has seen the owner's own data
    confirm_risky: bool = True   # at the "risky" level: False leaves out the questions that are not about careful mode
    level: str = "risky"         # how much the owner wants to be asked: one of LEVELS
    window: str = ""             # title of the window in front, for input tools
    app: str = ""                # the program behind that window ("WindowsTerminal", "iterm2"), "" when that isn't known
    control: str = ""            # name of the control about to be pressed, when known
    vault: str = ""              # the notes vault, whose Private folder is off limits
    app_dir: str = ""            # where JARVIS itself is installed: changing it needs a yes
    state_dir: str = ""          # JARVIS's own settings folder: off limits


@dataclass
class Decision:
    verdict: str
    kind: str = ""               # risky | send | careful | all (why a yes is needed)
    question: str = ""
    detail: str = ""
    reason: str = ""             # shown to the model when refused
    core: bool = False           # asked at every level: sending, deleting, paying, or what an attack would need
    money: bool = False          # it may spend money: asked even with "Bypass permissions"
    edit: bool = False           # it only writes or changes a file: done by itself with "Accept edits"


def _spelled(name: str) -> str:
    """A tool's name as words: make_payment, makePayment and MAKE-PAYMENT are all "make payment"."""
    return re.sub(r"[_\W]+", " ", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)).strip()


# A connector's tool that spends money. One that only looks something up ("list payments", "get order") does not.
_PAYING_TOOL = re.compile(r"\b(?:pay|purchase|buy|transfer|checkout|check out|subscribe|donate|withdraw|payout|order (?:now|item|items|food|product))\b|^order$|"
                          r"\b(?:make|create|send|submit|confirm|place|process|capture|execute|initiate|approve|authori[sz]e|complete|start|schedule|new|add|issue)\b.{0,24}"
                          r"\b(?:payments?|payouts?|orders?|purchases?|transfers?|transactions?|charges?|refunds?|subscriptions?|donations?|bids?|trades?|bookings?)\b", re.I)


def _allow() -> Decision:
    return Decision(ALLOW)


def _deny(reason: str) -> Decision:
    return Decision(DENY, reason=reason)


def _ask(kind: str, question: str, detail: str = "", core: bool = False, money: bool = False, edit: bool = False) -> Decision:
    return Decision(CONFIRM, kind, question[:200], redact(detail)[:700], core=core, money=money, edit=edit)


def _visible(name: str) -> str:
    """A control's name without the invisible marks some pages put in it (Gmail's Send button has them)."""
    return " ".join("".join(c for c in str(name) if unicodedata.category(c) not in ("Cf", "Cc")).split())


GOES_BY = "\nJARVIS or another AI goes by what this file says."
# The same files by name, in a command (jcc/phone.py acted_on knows them by path). A name that is put together inside the
# command is not seen here. "system" is also a word and a usual name for a folder of code: it is the vault's folder where a
# path starts with it or has the vault's own name before it (_names_one), or where something is put in it.
_FROM, _TO = r"(?:^|(?<=[\s\"'\\/=(>:,{;&|]))", r"(?=[\\/\s\"',;)}&|]|$)"
_GOES_BY = re.compile(r"\b(agents?(\.override)?|claude(\.local)?|gemini|inbox|skill|qwen|warp)\.md\b|\bprojects[\\/][^\\/]+[\\/]memory\.md\b"
                      r"|\bmcp\.json|\.claude\.json|claude_desktop_config|\bopencode\.json|\.(cursor|windsurf|cline)rules|copilot-instructions|\.instructions\.md\b"
                      rf"|{_FROM}\.(claude|codex|agents|gemini|cursor|git|obsidian|windsurf|kiro|roo|junie){_TO}"
                      r"|(?:^|(?<=[\s\"'=(>:,{;&|]))(\.\.?[\\/])*system[\\/]|[\\/]\.\.?[\\/]+system[\\/]"
                      r"|(^|[;|&(){\r\n]|\s/c\s)[ \t]*[\"']?(cd|chdir|sl|pushd|(set|push)-location|copy-item|cp|copy|robocopy|xcopy|move-item|mv|move|"
                      r"rename-item|ren|new-item|ni|mkdir|md|(set|add)-content|out-file|tee-object)\b[^;|&\r\n]*[\s:]([\"']?)system"
                      rf"{_TO}", re.I)


def _names_one(command: str, vault: str) -> bool:
    name = re.escape(Path(vault).name) if vault else ""
    return bool(_GOES_BY.search(command) or name and re.search(rf"{name}[\"']?[\\/]+system{_TO}", command, re.I))


def acted_on(path: str, vault: str) -> bool:
    """Whether JARVIS or another AI goes by what this file says, wherever it is and however its path is written."""
    from jcc import phone
    path = os.path.expandvars(str(path))
    if os.name != "nt":
        path = path.replace(":", "_")                  # (only Windows gives a colon in a name a meaning: "Call 10:30.md" is a plain note elsewhere)
    # (also with look-alike letters read as the plain ones, as a Mac does with some)
    return any(phone.acted_on(one, Path(vault or ".").absolute()) for one in {path, unicodedata.normalize("NFKC", path)})


def command_core(command: str) -> bool:
    """Whether a command deletes something, or is of the kind an attack would use. Asked about at every level."""
    text = " ".join(str(command).split())
    return bool(DELETE_COMMAND.search(text) or SYSTEM_COMMAND.search(text))


# Where a command begins: at the start, after what parts two commands, or after a word that only starts what follows it.
_BEGINS = r"(?:^|[|;&(){}\r\n`]|\s-exec(?:dir)?\s|\$[\w:]+\s*=)\s*"
_STARTER = (r"(?:(?:[&.]|[a-z_]\w*=\S*|env|exec|command|eval|call|time|nohup|nice|xargs|start|start-process|saps|open|xdg-open|explorer(?:\.exe)?|invoke-item|ii|"
            r"uv|poetry|pipenv|pdm|conda|run|if|then|do|else|while|until|!|[-/]\S+|\d+)\s+)*")
_ENDS = r"(?=[\s|;&(){}<>`]|$)"
# These start what may stand further on, after a title or options with values of their own: "timeout 5 ...", "Start-Process -WindowStyle Hidden ...".
_FURTHER = (r"(?:(?:start|start-process|saps|open|env|exec|timeout|gtimeout|nohup|nice|ionice|stdbuf|setsid|caffeinate|watch|xargs|uv|poetry|pipenv|pdm|conda)(?:\.exe)?"
            r"\s(?:[^|;&(){}<>`\r\n]*\s)?)?")
# These run what a file in the folder says (package.json, Makefile, conftest.py), whatever their own words are.
_RUNNER = (r"npm(?!\s+(?:ls|list|view|info|show|outdated|explain|why|search|root|prefix|help|-v|--version)(?![\w-]))|pnpm|yarn|bunx|uvx|pipx|g?make|nmake|cmake|ninja|just|rake|gradlew?|mvnw?|ant|sbt|bazel|"
           r"msbuild|dotnet(?!\s+--(?:info|version|list-\w+))|cargo|pytest|py\.test|tox|nox|jest|vitest|mocha|phpunit|rspec|bundle|composer|grunt|gulp|(?:go|swift|dart|flutter)\s+(?:run|test|generate)")
_SCRIPT = re.compile(rf"{_BEGINS}{_STARTER}{_FURTHER}(?:(?:[^\s|;&(){{}}<>]*[\\/])?(?:python[\d.]*w?|pyw?|node(?:js)?|deno|bun|tsx|ts-node|ruby|perl|php|lua|rscript|java|powershell|pwsh|cmd|bash|sh|zsh|dash|ksh|fish|{_RUNNER})(?:\.exe)?{_ENDS}|"
                     rf"[^\s|;&(){{}}<>]+\.(?:pyw?|[mc]?js|ts|sh|bash|zsh|psm?1|bat|cmd|rb|php|pl|vb[se]|jse|ws[fh]|hta|msix?|appx|scr|reg|lnk|url|jar|cpl|gadget|inf|pif|application|command|tool){_ENDS}|"
                     rf"(?!https?:)[^\s|;&(){{}}<>]*[\\/][^\s|;&(){{}}<>]*\.(?:exe|com){_ENDS})|"      # (by its path: a bare "notepad.exe" is one that is installed)
                     rf"{_BEGINS}(?:&\s+)?\.{{1,2}}[\\/](?:[^\s|;&(){{}}<>]*[\\/])?[^\s|;&(){{}}<>\\/.]+{_ENDS}|"
                     rf"{_BEGINS}(?:source|\.)\s+\S|(?<!&)&\s*[$(]", re.I)
# A program by its path, whatever its name ends in, and a PowerShell module by its file. Not the system's own programs, a web address, a sum ("10/4"),
# a value ("OUT=a/b") or a switch ("/t"), and not what follows a word that opens folders as well ("open ./notes").
_IN_WORD = r"[^\s|;&(){}<>]"
_SYSTEMS = (rf"(?:/(?:usr|bin|sbin|opt|nix|snap|system|library|applications)/|[a-z]:[\\/](?:windows[\\/](?![\\/]*temp[\\/])|program_files(?:__x86_)?[\\/])|"
            rf"%(?:programfiles|systemroot|windir)%[\\/])(?!{_IN_WORD}*\.\.)")
_GOES_ON = (rf"(?:(?:[&.!]|[a-z_]\w*={_IN_WORD}*|(?:/(?:usr/)?bin/)?(?:env|exec|command(?!\s+-v)|eval|call|time|nohup|nice|ionice|setsid|g?timeout|stdbuf|caffeinate|watch|xargs|"
            r"uv|poetry|pipenv|pdm|conda|run|if|then|do|else|while|until))(?:\s+(?:-\S*|\d+[smhd]?(?=\s)))*\s+)*")
_BY_PATH = re.compile(rf"(?:^|[|;&(\r\n`]|[%?]\s*\{{|\{{\s|\s-exec(?:dir)?\s|\$[\w:]+\s*=)\s*{_GOES_ON}(?!{_SYSTEMS}|[a-z_]\w*=|[a-z][\w+.-]+://|\d[\d.]*[a-z]{{0,2}}/[\d$(]|/[a-z](?:\s|$))"
                      rf"(?:\$(?:\{{(?:env:)?\w+\}}|(?:env:)?\w+)[\\/]+[a-z_.~]|(?![$\-@\[+#,:=*]){_IN_WORD}*?[\\/][\w.~%-])|"
                      rf"{_BEGINS}(?:import-module|ipmo|using\s+module)\s(?:[^|;&(){{}}<>`\r\n]*\s)?(?!{_SYSTEMS})(?:[$(]|{_IN_WORD}*(?:[\\/]|\.(?:ps[md]?1|dll|cdxml){_ENDS}))", re.I)

# Start-Process with a path that has no ending: PowerShell then looks for a program of that name. The path stands first, after options (some with a
# value of their own), or after -FilePath.
_VALUED = r"(?:a|cr|e|r|v(?!erbose)|wi|wo)"
_NO_ENDING = re.compile(rf"{_BEGINS}{_GOES_ON}(?:start-process|start|saps)\s+"
                        rf"(?:(?:[^|;&\r\n]*\s)?-f(?:i\w*)?(?:\s+|:\s*)|(?:-(?:{_VALUED}\w*(?:\s+|:\s*)(?:{_IN_WORD}*,\s+)*{_IN_WORD}+(?<!,)|(?!{_VALUED})\w+)\s+)*)"
                        rf"(?!{_SYSTEMS}|-|[a-z][\w+.-]+:|/[a-z](?:\s|$)|{_IN_WORD}*\.(?=\w*[a-z])\w{{1,8}}{_ENDS}|{_IN_WORD}*[\\/]\.{{0,2}}{_ENDS}){_IN_WORD}*[\\/]", re.I)
_ONE_FOLDER = re.compile(r"\s*(?:start-process|start|saps)\s+(?:-filepath\s+)?(?:([\"'])([^\"'`]+)\1|([^\s\"'`|;&(){}<>]+))\s*", re.I)


def _opens_folder(command: str) -> bool:
    """Whether a command only opens one folder of this computer, named in full, that is there. (Not where something beside it has the same name
    with an ending: that could be what is started.)"""
    only = _ONE_FOLDER.fullmatch(command)
    path = os.path.expanduser(re.sub(r"^\$(?:home|env:userprofile)\b", "~", only[2] or only[3], flags=re.I)) if only else ""
    if not re.match(r"[a-z]:[\\/]" if os.sep == "\\" else r"/[^/]", path, re.I):
        return False
    try:
        above, name = os.path.split(path)
        return os.path.isdir(path) and not any(one.lower().startswith(name.lower() + ".") for one in os.listdir(above))
    except (OSError, ValueError):
        return False

# The same with a bare name ("Start-Process later"): the folder it runs in is looked at before the installed programs.
# Every word is looked at, for the program may stand after the value of any option ("-WindowStyle Hidden later").
_STARTS = re.compile(rf"{_BEGINS}{_GOES_ON}(?:start-process|start|saps)\s([^|;&\r\n]*)", re.I)
_BARE = re.compile(r"(?:^|(?<=[\s:,(]))(?![-$])([^\s|;&(){}<>`,:\\/]+)(?=[\s,)}]|$)")
_IN_QUOTES = re.compile("[\"\u201c-\u201f]([^\"\u201c-\u201f\r\n]*)[\"\u201c-\u201f]|['\u2018-\u201b]([^'\u2018-\u201b\r\n]*)['\u2018-\u201b]")
_OPTION_WORDS = {"hidden", "normal", "minimized", "maximized", "open", "runas", "print", "edit"}      # (values of -WindowStyle and -Verb)
_MOVES = re.compile(rf"{_BEGINS}(?:cd|chdir|sl|set-location|pushd|push-location)\s", re.I)


def _starts_here(command: str, folder: str) -> bool:
    """Whether a command starts something by a bare name that lies in the folder it runs in. After a change of folder that isn't known: then any
    name counts that isn't an installed program's."""
    command = re.sub(r"`\r?\n", " ", command)
    quoted: list[str] = []
    def whole(found) -> str:                   # (a name in quotes may have spaces and brackets in it: it stands as one word)
        quoted.append((found[1] or found[2] or "").strip().lower())
        return f"\x01{len(quoted) - 1}\x01"
    names: set[str] = set()
    for text in (re.sub("[\"'\u2018-\u201f`]", "", command), _IN_QUOTES.sub(whole, command)):
        for part in _STARTS.findall(text):
            words = [quoted[int(word[1:-1])] if re.fullmatch(r"\x01\d+\x01", word) else word for word in _BARE.findall(part.lower())]
            # (A later word that names a document in full is what a program is to open, not what is started.)
            names.update(word for n, word in enumerate(words) if word and (n == 0 or "." not in word or RUNNABLE.search(word)))
    if not names:
        return False
    if _MOVES.search(command):
        return any(not shutil.which(name) for name in names - _OPTION_WORDS)
    try:
        there = [one.lower() for one in os.listdir(os.path.expanduser(folder or "~"))]
    except (OSError, ValueError):
        return False
    return any(one == name or one.startswith(name + ".") and RUNNABLE.search(one) for one in there for name in names)


def starts_script(command: str) -> bool:
    """Whether a command starts an interpreter, a shell, a script or program file, or what a folder's own files say, going by its words. What that
    then does isn't known here."""
    def plain(quoted) -> str:                  # (what is in quotes is one word, but for what a shell runs in it)
        said = quoted[0][1:-1]
        return said if quoted[0][0] == '"' and "$(" in said else re.sub(r"[\s|;&(){}<>]", "_", said)
    def run(quoted) -> str:                    # (the same, without what is only a text there: a value, and in PowerShell what a command begins with)
        before = quoted.string[:quoted.start()].rstrip(" \t")
        value = before.endswith(("=", "(")) and not before.endswith("$(") or os.name == "nt" and (not before or before[-1] in "\n;|{")
        return "" if value else plain(quoted)
    def words(said: str, quoted) -> str:
        return re.sub("[\"'\u2018-\u201f]", "", said) if re.search("[\u2018-\u201f#`]|--%|\\\\[\"']", said) else re.sub(r"\"[^\"]*\"|'[^']*'", quoted, said)
    text = re.sub(r"[\r\n]\s*", "\n", str(command))
    text, paths = words(text, plain), words(text.replace(" `\n" if os.name == "nt" else " \\\n", " "), run)      # (a line that goes on is one command)
    if any(kind.search(one) for kind, said in ((_SCRIPT, text), (_BY_PATH, paths)) for one in (said, re.sub(r"[`\\]", "", said))):      # (a shell drops these marks inside a word)
        return True
    return bool(_NO_ENDING.search(text.replace("`", ""))) and not _opens_folder(str(command))


# Looking, but written to a file. A program takes a long option shortened ("--outp"), several short ones as one ("-bfnro"),
# and the shell drops quotes inside a word ("--out"put): so this looks at the words without their quotes.
# PowerShell's own options, which often stand further on in the line, are let through only as whole words, and only where
# PowerShell runs them: another shell's sort reads "-force" as letters.
_SPARED = r"(?!(?:property|expandproperty|notmatch|notlike|autosize|force|noelement)(?=[\s:]|$))" if os.name == "nt" else ""
_INTO_FILE = re.compile(r"\s--ou(?!tdated)|\b(sort|tree)\b(?!-object).*\s(--co(?=m|=|\s|$)|--o|/o|-" + _SPARED + r"\w*o)", re.I)
# Looking, but at another computer: its name alone can carry something out, and Windows offers it the owner's sign-in.
# (Not a web address, and not C:\\folder. PowerShell takes the start of an option's name for the whole.)
_ELSEWHERE = re.compile(r"(?<![\w.~\\/])(?<!https:)(?<!http:)(?<!\s[a-z]:)[\\/]{2}|\b(get-\w+|gps|gsv|ps|gcm)\b.*\s-(?!(?:commandtype|count|context|contains|clike|cmatch|ceq)(?=[\s:]|$))"
                        r"(c|co\w*|ci\w*|cn|pss\w*|ses\w*)(?=[\s:]|$)|(?<![\w.~/])/(net|afs|network/servers)/|\b(tasklist|systeminfo)\b.*\s[/-]s\b|win32_pingstatus", re.I)
# Asking a program for its version. Any other program, or any other word, could be something in the folder that is run; and
# some programs (yarn, pnpm, cargo) let a file in the folder say what answers.
_VERSION = re.compile(r"(node|npm|npx|python3?|py|pip3?|git|java|javac|go|dotnet|gh|docker|code|claude|codex|ruby|php|deno|bun|uv|gcc|g\+\+|clang|clang\+\+|make|cmake|rustc|perl|dart|swift|psql|mysql|sqlite3|pwsh|powershell)\s+--version"
                      r"|(node|npm|git|ruby|php)\s+-v|(python3?|py|pip3?)\s+-V|(java|javac|ffmpeg)\s+-version|(go|git|gh|openssl|adb)\s+version", re.I)
_GIT_LISTS = {"-a", "-r", "-v", "-vv", "-l", "-n", "--list", "--all", "--remotes", "--verbose", "--show-current", "--column", "--no-column"}
_GIT_ASKS = re.compile(r"--(sort|format|color|contains|no-contains|merged|no-merged|points-at)(=.*)?")


# On a Mac and on Linux these only look in the forms named here: "date 1225" and "hostname den" set them, and "sls" is another program.
_ASKS_ONLY = {"date": re.compile(r"-[uRIj]+|--(utc|universal|rfc-(email|2822)|iso-8601(=\w+)?)"), "hostname": re.compile(r"-[fsiIdA]|--(fqdn|short|long|ip-address)")}


def _asks_only(first: str, rest: list[str]) -> bool:
    if os.name == "nt":
        return True
    if first == "sls":
        return False
    if first == "date":                                        # (its pattern may stand in quotes, with blanks in it; what comes after it still counts)
        rest = re.sub(r"""(?<!\S)("\+[^"]*"|'\+[^']*'|\+[^\s"']*)(?!\S)""", "", " ".join(rest)).split()
    return first not in _ASKS_ONLY or all(_ASKS_ONLY[first].fullmatch(word) for word in rest)


def _git_looks(words: list[str]) -> bool:
    """Whether a git command only looks. Those that also change things count as looking only in the forms named here."""
    does, rest = words[1].lower(), words[2:]
    if does not in _GIT_READ:
        return False
    if does == "stash":
        return not rest or rest[0] in ("list", "show")           # (a bare "git stash" puts work aside, and nothing is lost by it)
    if does == "remote":
        return not rest or rest in (["-v"], ["--verbose"]) or rest[0] == "get-url"
    if does in ("branch", "tag"):                                 # (a name by itself would make one)
        options = [word for word in rest if word.startswith("-")]
        return all(word in _GIT_LISTS or _GIT_ASKS.fullmatch(word) for word in options) and (
            len(options) == len(rest) or any(word in ("-l", "--list") or re.match(r"--(no-)?(contains|merged)|--points-at", word) for word in options))
    return True


def command_kind(command: str) -> str:
    """blocked | risky | read (changes nothing) | normal."""
    text = " ".join(str(command).split())
    if BLOCKED_COMMAND.search(text) or OWN_ADDRESS.search(text):
        return "blocked"
    if RISKY_COMMAND.search(text):
        return "risky"
    # What is in quotes is only text; a bracket outside them runs what is in it. Where a quote may not be what it looks like
    # (in a comment, after a backslash), nothing is taken for quoted.
    def outside(said: str) -> str:
        return said if re.search("[\u2018-\u201f#]|--%|\\\\[\"']", said) else re.sub(r"\"[^\"]*\"|'[^']*'", "", said)
    bare = outside(text)
    if re.search(r"[^\S \t\r\n]", outside(str(command))):          # (a blank to Python that is part of a name to a shell)
        return "normal"
    if _INTO_FILE.search(re.sub("[\"'\\\\]", "", text)) or _ELSEWHERE.search(re.sub("[\"']", "", text)):
        return "normal"
    if any(mark in text for mark in (">", "{", "$(", "`")) or "(" in bare or "<" in bare or re.search(r"\$(?!env:\w+|home\b|pwd\b|null\b|true\b|false\b|_\b)", text, re.I):
        return "normal"
    for segment in re.split(r"[|;&\r\n]+", str(command)):
        words = segment.strip().split()
        if not words:
            continue
        first = words[0].lower().strip("&")
        if first == "git" and len(words) > 1 and _git_looks(words):
            continue
        if _VERSION.fullmatch(segment.strip()):
            continue
        if first not in _READ_ONLY or not _asks_only(first, words[1:]):
            return "normal"
    return "read"


def reads_content(command: str) -> bool:
    return bool(_READS_CONTENT.search(str(command)))


def _real(path: str) -> str:
    text = _full(path)
    if os.sep != "\\":
        text = text.replace("\\", "/")              # a path written the Windows way is still a path: "..\Private" must not slip past
    return os.path.realpath(text)


def _norm(path: str) -> str:
    try:
        # Lower case on every system: a Mac's disk ignores case too, so "Vault/private" must count as "Vault/Private".
        return os.path.normcase(_real(path)).replace("/", "\\").lower()
    except (OSError, ValueError):
        return str(path).lower().replace("/", "\\")


def inside(path: str, folder: str) -> bool:
    if not folder:
        return False
    target, base = _norm(path), _norm(folder).rstrip("\\")
    return target == base or target.startswith(base + "\\")


def _full(path: str) -> str:
    """A path with its variables read. One that is whole already is what a tool opens as it stands (Toolbox._path): nothing in it
    is read a second time, or another file would be judged than the one that is opened."""
    text = str(path).strip().strip('"')
    return text if os.path.isabs(text) else os.path.expandvars(os.path.expanduser(text))


def _elsewhere(flat: str) -> bool:
    """Windows' own long form, or a whole disk of a computer by the network. (A share that is only hidden, "homes$", is an ordinary one.)"""
    parts = flat[2:].split("\\")
    return flat.startswith("\\\\") and (parts[0] in ("?", ".", "") or len(parts) > 1 and bool(re.fullmatch(r"(?:[a-z]|admin|ipc)\$", parts[1].rstrip(" ."), re.I)))


def place(path: str) -> str | None:
    r"""Where a path really leads: the file is opened for a moment and the system says what was opened (jcc/realfile.py). For
    one that is not there yet, its nearest folder that is. None where that cannot be told for certain, or where the path is one
    no program needs: Windows' own long form ("\\?\C:\..."), a disk of a computer by the network ("\\localhost\C$\..."), a part
    of a file ("note.md::$DATA"), a drive without a folder ("C:note.md")."""
    from jcc import realfile
    text = _full(path)
    try:
        if os.sep == "\\":
            flat = text.replace("/", "\\")
            if _elsewhere(flat) or ":" in flat[2:] or flat[1:2] == ":" and flat[2:3] != "\\":
                return None
            text = os.path.abspath(text)               # (Windows itself says what dots and spaces come to, as it does when a file is opened)
            if _elsewhere(text):
                return None
        else:
            if "\\" in text and ".." in text and os.path.isabs(text):
                return None                            # (a name may hold a backslash here: which folder ".." leaves is not certain)
            if not os.path.lexists(text):
                text = text.replace("\\", "/")          # a path written the Windows way is still a path: "..\Private" must not slip past
            text = os.path.join(os.getcwd(), text)
        there, rest = text, []
        while not os.path.lexists(there):
            above, name = os.path.split(there)
            if above == there:
                return os.path.normpath(text)          # (a drive that is not there)
            there, rest = above, [name, *rest]
        if ".." in rest:                               # (out of a folder that is not there, so with no link in it)
            return place(os.path.normpath(os.path.join(realfile.led(there), *rest)))
        if os.sep == "\\":
            rest = [name.rstrip(" .") for name in rest]      # (Windows leaves these out of a name it makes)
            if "" in rest:
                return None
        real = os.path.join(realfile.led(there), *(name for name in rest if name not in ("", ".")))
    except (OSError, ValueError):
        return None
    return None if _elsewhere(real) else real


def _part_of(real: str, folder: str) -> list[str] | None:
    """The folders and the name of a real path below this folder, in small letters, or None when it is not in it."""
    if not folder:
        return None
    target, base = os.path.normcase(real).replace("/", "\\").lower(), _norm(folder).rstrip("\\")
    if target == base or target.startswith(base + "\\"):
        return target[len(base):].strip("\\").split("\\")
    # The same folder can have another name (a shared folder of this computer, a Mac's other ways to its disk): the disk is asked.
    from jcc.phone import in_vault
    rel = in_vault(Path(real), Path(folder))
    return rel.lower().split("/") if rel is not None else None


_PRIVATE_FOLDER = "JARVIS's tools do not open notes in your Private folder."
UNSURE = "JARVIS cannot tell for certain which file that path leads to. Write it the ordinary way, in full and with no link in it."


def _private_place(real: str, vault: str) -> str | None:
    """Why an AI may not have what lies at this real path, as far as the notes go."""
    parts = _part_of(real, vault)
    if parts is None:
        return None
    if "private" in parts:
        return _PRIVATE_FOLDER
    from jcc import privacy
    return "That note is marked private, so JARVIS's tools do not open it." if privacy.marked(real) else None


def path_problem(path: str, vault: str = "", state_dir: str = "") -> str | None:
    text, real = str(path), place(path)
    if SECRET_PATH.search(text) or SECRET_PATH.search(_norm(text)) or real and SECRET_PATH.search(real):
        return "JARVIS does not open or change password, key, browser-profile or system files."
    if real is None:
        return UNSURE
    problem = _private_place(real, vault)
    if problem:
        return problem
    if _part_of(real, state_dir) is not None:
        return "JARVIS's own settings folder is off limits."
    return None


_QUOTES = str.maketrans("“”„‘’‚‛", "\"" * 3 + "'" * 4)
_LOOSE, _TIGHT = r"\s\"';|&()<>", r"\s\"';|&()<>,{}=@+\[\]"
_HELD = 0xE000                                         # (a character that was written so as to be only itself is put here while the words are parted)


_CURLY = "“”„‘’‚‛"


def _held(char: str) -> str:
    return chr(0xF8F0 + _CURLY.index(char)) if char in _CURLY else chr(_HELD + ord(char)) if ord(char) < 0x18F0 else char


def _let_go(text: str) -> str:
    return re.sub("[\ue000-\uf8f6]", lambda m: _CURLY[ord(m[0]) - 0xF8F0] if ord(m[0]) >= 0xF8F0 else chr(ord(m[0]) - _HELD), text)


def _words(command: str) -> set[str]:
    """What in a command could be a path: each word, in quotes or not, the words inside what is in quotes, and what follows a
    colon or a plus ("/in:C:\\a.md", "HEAD:a.md"). It is read in every way a shell might, as only one of them has to be a private note."""
    windows, found, level = os.sep == "\\", set(), {command}
    for _ in range(3):
        quoted = set()
        for text in level:
            text = re.sub(r"`(.)" if windows else r"\\(.)", lambda m: _held(m[1]), text)
            forms = {text}
            if windows:                                # (a quote mark written twice inside quotes is that mark)
                forms.add(re.sub("(['‘’‚‛])['‘’‚‛]|([\"“”„])[\"“”„]", lambda m: _held(m[1] or m[2]), text))
            for form in forms | {form.translate(_QUOTES) for form in forms}:
                for ends in (_LOOSE, _TIGHT):
                    for word in re.findall(rf"(?:\"[^\"]*\"|'[^']*'|[^{ends}])+", form):
                        found.add(re.sub(r"[\"']", "", word))
                        quoted |= {one or other for one, other in re.findall(r"\"([^\"]*)\"|'([^']*)'", word)}
        level = {_let_go(text) for text in quoted} - {""}
        found |= level
    found = {_let_go(word).strip() for word in found}
    for word in list(found):
        found |= {word[at.end():] for at in list(re.finditer("[:+]", word))[:8]}
    return found - {""}


def _here(host: str) -> bool:
    host = host.lower().rstrip(".")
    return host in ("localhost", "::1", platform.node().lower()) or host.startswith("127.") or host.endswith(".ipv6-literal.net")


NAMED = (" The command has that name in it as a word of its own, and JARVIS cannot tell whether it means the folder or only the word."
         " If only the word is meant, write it differently, or run the command in another folder.")


def _command_problem(command: str, folder: str, vault: str) -> str | None:
    """The same for the folder a command runs in and the files it names in full or from there. What it works out by itself
    (with a variable of its own, a wildcard, a script, or by going to another folder first) is not known here."""
    windows, base = os.sep == "\\", _norm(vault).rstrip("\\")
    away = windows and not base.startswith("\\\\")     # (no other computer is asked for anything only because a command names it)
    tail = base[2:] if base[1:2] == ":" else base
    flat = re.sub(r"[\"'`]", "", (command if windows else re.sub(r"\\(.)", r"\1", command)).translate(_QUOTES)).replace("/", "\\").lower()
    if re.search(re.escape(re.sub(r"[\"'`]", "", tail.translate(_QUOTES))) + r"\\+private(?!\w)", flat):
        return _PRIVATE_FOLDER
    if folder and away and folder.replace("/", "\\").startswith("\\\\"):
        if _here(folder[2:].replace("/", "\\").split("\\")[0]) or _elsewhere(folder.replace("/", "\\")):
            return UNSURE
        here = folder
    else:
        here = folder if folder and os.path.isdir(folder) else os.path.expanduser("~")      # (as run_shell takes it)
        if folder:
            real = place(folder)
            problem = UNSURE if real is None else _private_place(real, vault)
            if problem:
                return problem
    only_the_word = None
    for word in _words(command):
        bare = word.lower() == "private"
        word = re.sub(r"^(?:-{1,2}[\w-]+[:=]|(?:[\w.]+\\)?FileSystem::)", "", word, flags=re.I)
        word = re.sub(r"^file:(?://\w*)?/+", "" if windows else "/", word, flags=re.I)
        word = re.sub(r"\$env:(\w+)", lambda m: os.environ.get(m[1], m[0]), re.sub(r"\$(?:env:)?home\b", lambda m: os.path.expanduser("~"), word, flags=re.I), flags=re.I)
        word = os.path.expandvars(os.path.expanduser(word))
        if not word or "://" in word:
            continue
        if windows:
            word = word.replace("/", "\\")
            if word.startswith("\\\\"):
                if _elsewhere(word) and tail in os.path.abspath(word).lower():
                    return UNSURE
                if away and not _here(word[2:].split("\\")[0]):
                    continue
            elif word[1:2] == ":" and word[2:3] != "\\":
                word = word[2:]                        # ("C:note.md": from the folder it runs in)
            stream = word.find(":", 2)
            word = word[:stream] if stream > 0 else word           # ("note.md::$DATA" is the note)
        whole = os.path.join(here, word)
        if away and whole.startswith("\\\\") and not word.startswith("\\\\"):
            continue
        if not re.search(r"[\\/]", word) and not os.path.lexists(whole):
            continue                                   # (no such file, and the folder it would be in was judged)
        real = place(whole)
        problem = (UNSURE if tail in word.replace("/", "\\").lower() else None) if real is None else _private_place(real, vault)
        if problem and not bare:
            return problem
        only_the_word = only_the_word or problem
    return only_the_word and only_the_word + NAMED         # (said only where nothing else in the command is a private note)


PLAN_FIRST = ("Plan mode is on: the owner wants a plan before anything is changed, so this was not done. Look around as much as "
              "you need, then write the plan as a short numbered list and end by asking whether to go ahead.")


def opens_app(tool: str, args) -> bool:
    """pull_up starts a program when what it pulls up is one: the same as open_app then, and not only something shown."""
    return tool == "pull_up" and isinstance(args, dict) and args.get("what") == "app" and args.get("do") in (None, "", "open")


def decide(tool: str, args: dict, ctx: Context) -> Decision:
    """The single place where an assistant action is allowed, held for a yes, or refused."""
    prepares = tool == "use_accounts" and bool((args or {}).get("prepare"))
    if prepares:                                 # (what would be refused is not got ready either)
        after = decide(tool, {"request": args.get("request"), "change": True}, ctx)
        if after.verdict == DENY:
            return after
    decision = _decide(tool, args, ctx)
    starts = opens_app(tool, args)
    looks = tool in QUIET_TOOLS and not starts or tool in PLAN_LOOKS or tool == "use_outlook" or (tool == "use_accounts" and not (args or {}).get("change"))
    if ctx.level == "plan" and decision.verdict != DENY and not looks:
        return _deny(PLAN_FIRST)
    if ctx.level == "all" and decision.verdict == ALLOW and (tool not in QUIET_TOOLS or starts) and not prepares:
        given = args if isinstance(args, dict) else {}
        what = {**dict.fromkeys(("open_app", "pull_up"), "open " + str(given.get("name", "that app"))[:40]), "open_website": "open that web page", "open_file": "open that file",
                "click": "click there", "click_control": "press “" + (ctx.control or str(given.get("name", "")))[:40] + "”",
                "type_text": "type that", "type_into": "type that", "press_keys": "press " + str(given.get("keys", "that key"))[:30],
                "run_command": "run that command", "write_file": "write that file", "play_music": "play that", "play_show": "put that on",
                "write_email": "write that email", "get_ready": "open your apps" if given.get("action") == "run" else "change what “Get everything ready” opens", "use_outlook": "look this up in your Outlook"}.get(tool, "use " + tool.replace("_", " "))
        return _ask("all", f"Shall I {what}?", redact(str(given))[:300])
    return decision


def _decide(tool: str, args: dict, ctx: Context) -> Decision:
    args = args if isinstance(args, dict) else {}
    careful = ctx.exposed
    input_tool = tool in ("click", "type_text", "press_keys", "scroll", "click_control", "type_into", "see_screen", "list_controls", "point_at", "read_window")
    if input_tool and PRIVATE_WINDOW.search(ctx.window or ""):
        return _deny("A private window (banking, payment, passwords or security) is in front. Ask the user to do this part themselves.")
    if input_tool and OWN_WINDOW.search(ctx.window or ""):
        return _deny("That is JARVIS's own window. Use focus_window to choose the app or page to work in.")

    if tool in ("open_app", "list_projects", "create_project", "set_timer", "set_reminder", "list_reminders", "cancel_reminder",
                "add_note", "scroll", "see_screen", "list_controls", "media", "list_windows", "focus_window", "move_window", "wait", "set_volume",
                "set_brightness", "lock_pc", "find_files", "read_clipboard", "write_clipboard", "play_music", "play_show", "write_email",
                "point_at", "clear_marks", "read_window", "undo"):       # (point_at and clear_marks only draw a ring: nothing is pressed;
            # undo only puts back what JARVIS itself changed a moment ago, and only where that is still as it left it: jcc/undo.py)
        return _allow()

    if tool in ("list_sites", "site_read", "site_change"):
        # The owner's connected websites (jcc/sites.py): reading them, and making a change into a preview on this computer.
        return _allow()
    if tool == "pull_up":
        # A panel in JARVIS's own window: the assistant learns that it is shown, never what is in it. The town in a forecast
        # is the one thing that leaves this computer, so it has the same rule as the weather itself.
        if careful and ctx.private and args.get("what") == "weather" and args.get("name") and args.get("do") in (None, "", "open"):
            return _ask("careful", "Shall I send this to an outside service?", str(args.get("name")))
        return _allow()
    if tool == "customise":
        # How JARVIS looks and talks: plain values from short lists (jcc/customise.py), shown at once with a way to undo them. What
        # it may do and when it asks first are not among them. It stays that way on other days, so it is asked about when
        # something other than its owner may be behind the request.
        if careful:
            what = {"undo": "undo the last change to how I look and talk", "reset": "put how I look and talk back to standard"}.get(str(args.get("do")),
                                                                                                         "change how I look or talk")
            return _ask("careful", f"Shall I {what}?", redact(f"{args.get('setting') or ''}: {args.get('value') or ''}")[:200] if args.get("setting") else "", core=True)
        return _allow()
    if tool == "camera":
        # In JARVIS's own window, with a sign while it is on. Putting it on is asked about when something other than its owner
        # may be behind the request, at every level; looking needs it to be on already.
        if careful and args.get("do") in (None, "", "open"):
            return _ask("careful", "Shall I turn your camera on?", "A picture is sent to the AI only when you ask about what it sees.", core=True)
        return _allow()
    if tool in ("draft_email", "show_answer"):
        # A card in JARVIS's own window (jcc/cards.py). Writing on it sends nothing; sending the draft has its own question.
        return _allow()
    if tool == "get_ready":
        # Its owner's own list of apps. Running or showing it is what they set it up for; what is on it stays, and is opened
        # another day with no question, so a change is asked about when something else may be behind the request.
        if careful and args.get("action") in ("add", "remove"):
            change = "add this to" if args.get("action") == "add" else "take this out of"
            return _ask("careful", f"Shall I {change} what “Get everything ready” opens?", str(args.get("name", "")), core=True)
        return _allow()
    if tool == "app_help":
        # JARVIS's own guides and data map (jcc/app_help.py): read on this computer, nothing sent anywhere.
        return _allow()
    if tool == "site_publish":
        # Out in the world, in the owner's name: asked about like sending, after the owner has seen the preview.
        return _ask("send", f"Shall I publish this change to {str(args.get('site') or 'your website')[:80]}?", str(args.get("summary") or args.get("change", ""))[:300],
                    core=True)

    if tool == "connector":
        # A tool from a connector the owner added (Gmail, a calendar...). Trusted in a clean chat; asked about in careful mode.
        name = _spelled(str(args.get("tool", "")).split("__")[-1])[:60] or "a connector"
        pays = bool(_PAYING_TOOL.search(name))
        if pays or re.search(r"\b(send|reply|forward|post|publish|delete|remove|trash|pay|purchase|buy|transfer)\b", name, re.I):
            return _ask("send", f"Shall I use {name}?", str(args.get("input", "")), core=True,
                        money=pays)
        return _ask("careful", f"Shall I use {name}?", str(args.get("input", ""))) if careful else _allow()

    if tool == "use_accounts":
        # The owner's email, calendar and other online accounts (jcc/online.py). Looking something up is done by a helper
        # that can only read. Anything that sends, creates, changes or deletes is always the owner's call, whatever the
        # setting: it is done in their name, out in the world. A helper gets it ready first (prepare: it only looks things up),
        # and the question shows the very call that is run after a yes. Connecting an account is asked about before anything.
        request = str(args.get("request", ""))
        from jcc.online import wants_connection
        if args.get("change") or args.get("prepare") and wants_connection(request):
            decision = _ask("send", "Shall I do this in your online accounts?", request, core=True)
            if args.get("call"):                 # (all of it, however long: jcc/composio_gate.py SHOWN)
                decision.detail = redact("\n\n".join([request, *(_spelled(str(one["tool_slug"])).lower() + (f" (account: {one['account']})" if one.get("account") else "")
                                                                 + ("\n" + json.dumps(one["arguments"], ensure_ascii=False, indent=1) if one["arguments"] else "") for one in args["call"])]))
            return decision
        if args.get("prepare"):
            return _allow()                      # (one question for one change: about the call itself. With no call to show, see Assistant.gate, "unasked")
        # (When an app cannot be asked directly, the helper gets the request as it was worded: so that is always shown too.)
        otherwise = f"\nIf that does not work, a helper looks up: {request}"
        if isinstance(args.get("mail"), dict):
            # Gmail is asked with these words, not with the request: so they are what the owner is shown (jcc/online.py, find_mail).
            find = args["mail"]
            exact = [f"{label} “{' '.join(str(find[name]).split())[:120]}”" for name, label in (("from", "from"), ("words", "about")) if find.get(name)]
            exact += ["unread"] if find.get("unread") is True else []
            exact += [f"from the last {str(find['days'])[:10]} days"] if find.get("days") else []
            exact = ", ".join(exact) or "the newest in the inbox"
            whole = args.get("full") is True
            return _ask("careful", "Shall I read this email in your Gmail?" if whole else "Shall I look for these emails in your Gmail?",
                        ("The whole text of the newest email: " if whole else "Who, when and the subject of emails: ") + exact + otherwise) if careful else _allow()
        direct = {"github": "Your open pull requests, reviews asked of you and issues assigned to you, in GitHub.",
                  "schoolwork": "Your courses, their work and what you have handed in, in Google Classroom."}.get(str(args.get("look") or ""))
        return _ask("careful", "Shall I look this up in your online accounts?", direct + otherwise if direct else request) if careful else _allow()

    if tool == "use_outlook":
        # The owner's mail and calendar in classic Outlook on this PC (jcc/outlook.py): it only reads, and only the accounts
        # the owner switched on. Sending goes through send_email, which is always asked about.
        what = " ".join(str(args.get(key) or "") for key in ("action", "folder", "query", "from_person") if args.get(key))
        return _ask("careful", "Shall I look this up in your Outlook?", what[:300]) if careful else _allow()

    if tool == "chat_history":
        return _allow()            # (this chat's own earlier messages: what this same AI is told of anyway)

    if tool == "recall_memory":
        # The owner's Hindsight memory (jcc/hindsight.py): read only. In a chat that read outside content, what it holds could be
        # carried off, so it is asked about there, as the owner's mail is.
        return _ask("careful", "Shall I look this up in your memory?", str(args.get("query", ""))[:300]) if careful else _allow()

    if tool in ("remember", "forget"):
        # Memory is read at the start of every future chat, so outside content must not be able to write it.
        fact = str(args.get("fact") or args.get("words") or "")
        if careful:
            return _ask("careful", "Shall I change what I remember about you?", fact, core=tool == "remember" and bool(_SUSPECT_FACT.search(fact)))
        return _allow()

    if tool == "build_with_coding_agents":
        return _ask("careful", "Shall I start the coding agents on this?", str(args.get("task", ""))) if careful else _allow()

    if tool in ("make_image", "weather"):
        if careful and ctx.private:
            return _ask("careful", "Shall I send this to an outside service?", str(args.get("description") or args.get("place") or ""))
        return _allow()

    if tool == "where_to_watch":
        return _allow()                 # (only the title and the country go to the lookup)
    if tool == "find_videos":
        return _ask("careful", "Shall I search YouTube for this?", str(args.get("query", ""))) if careful and ctx.private else _allow()

    if tool in ("open_website", "read_web_page"):
        if args.get("search"):
            return _allow()
        target = str(args.get("address_or_search") or args.get("url") or "")
        parsed = urlparse(target if re.match(r"^https?://", target, re.I) else "")
        if not parsed.hostname:
            return _allow()
        carries_data = bool(parsed.query) or len(parsed.path) > 90 or bool(parsed.fragment)
        if careful and ctx.private and carries_data:
            # A search is a few words. A long address could be carrying the owner's own data away: that is asked about at every level.
            return _ask("careful", "Open this web address?", target, core=len(parsed.query) + len(parsed.fragment) > 160 or len(parsed.path) > 160)
        return _allow()

    if tool in ("click", "click_control"):
        name = _visible(ctx.control or str(args.get("name") or ""))
        where = f" in {ctx.window[:50]}?" if ctx.window else "?"
        right = args.get("button") == "right" and not _on_mac()      # (it pastes in most command windows; on a Mac a menu comes up)
        if _prompt(ctx) and (right or re.match(r"\W*paste\b", name, re.I)):
            return _ask("risky", "Shall I click in the command window?" if right else f"Shall I press “{name.strip()[:40]}”" + where, _TYPED_THERE, core=True)
        if name and SEND_BUTTON.search(name):
            return _ask("send", f"Shall I press “{name.strip()[:40]}”" + where, "This sends it.", core=True)
        if name and DELETE_BUTTON.search(name):
            return _ask("send", f"Shall I press “{name.strip()[:40]}”" + where, "This deletes or removes something.", core=True)
        if name and (PAY_BUTTON.search(name) or PAYS.search(name)):
            return _ask("send", f"Shall I press “{name.strip()[:40]}”" + where, "This may spend money.", core=True, money=True)
        if careful and args.get("double") and (answers := _starts_file(name, ctx)):
            return answers
        if re.fullmatch(r"\W*ok\W*", name, re.I) and re.fullmatch(r"\s*run\s*", ctx.window or "", re.I):      # (the Run box: its OK is Enter)
            return _ask("risky", f"Shall I press “{name.strip()[:40]}”" + where, _TYPED_THERE, core=True)
        if name and OUTWARD_BUTTON.search(name):
            return _ask("send", f"Shall I press “{name.strip()[:40]}”" + where, "This may send, buy, delete or agree to something.")
        if tool == "click" and not name and careful and MESSAGING_WINDOW.search(ctx.window or ""):
            return _ask("careful", f"Shall I click in {ctx.window[:50]}?", "JARVIS cannot tell what this button does. It could be Send.", core=True)
        return _allow()

    if tool in ("type_text", "type_into"):
        text = str(args.get("text", ""))
        if redact(text) != text:
            return _deny("That looks like a password or key. JARVIS never types those; ask the user to type it.")
        breaks = "\n" in text or "\r" in text              # (a line break is typed as Enter)
        enter = bool(args.get("press_enter")) or breaks
        there, titled = _command_window(ctx), _command_title(ctx)
        if (there or titled) and command_kind(text) == "blocked":
            return _deny("JARVIS does not type commands that touch disks, saved passwords, browser profiles or the system's security.")
        if there:       # (the note before the text, which may be long enough to push it out of what is shown)
            return _ask("risky", "Shall I type this into the command window?", (_TYPED_THERE + "\n" if enter else "") + text, core=enter or command_core(text))
        if args.get("press_enter") and MESSAGING_WINDOW.search(ctx.window or "") or breaks and CHAT_WINDOW.search(ctx.window or ""):
            # In a chat app Enter sends. In a mail window it only starts a new line (ctrl+enter is what sends there).
            return _ask("send", f"Shall I send this in {ctx.window[:50]}?", text, core=bool(CHAT_WINDOW.search(ctx.window or "")) or titled and command_core(text))
        if careful and enter and _file_window(ctx):
            if not text.strip():
                return _decide("press_keys", {"keys": "enter"}, ctx)
            for name in (line.strip(" \t\"") for line in re.split(r"[\r\n]+", text.strip())):
                # (its address bar starts what is named there, and a name typed among the files selects the one that Enter opens; on a Mac Enter renames it)
                if (RUNNABLE.search(name) or not _on_mac() and (not re.search(r"[\\/]", name) or re.search(r"\s[/-]\w", name))) and (answers := _starts_file(name, ctx)):
                    return answers
        if titled or CODE_APP.search(_program(ctx)) and command_core(text):
            return _ask("risky", "Shall I type this into the command window?", text, core=command_core(text))
        return _allow()

    if tool == "press_keys":
        keys = set(str(args.get("keys", "")).lower().replace(" ", "").split("+"))
        if _on_mac():
            from jcc import macdesk
            keys = macdesk.plain_keys(keys)            # ("command" and "win" are cmd, "option" is alt)
            if macdesk.never(keys):
                return _deny("That shortcut is reserved for macOS: it logs out, locks the Mac or force-quits.")
            if keys == {"cmd", "space"}:
                return _ask("risky", "Shall I open Spotlight?", "It can start any program.")
            if {"cmd", "alt"} <= keys and ({"delete", "del", "backspace"} & keys):
                return _ask("risky", "Shall I press " + "+".join(sorted(keys)) + "?", "This deletes for good, skipping the Trash.", core=True)
            if keys in ({"cmd", "delete"}, {"cmd", "del"}, {"cmd", "backspace"}):
                return _ask("careful" if careful else "risky", "Shall I press Command-Delete" + (f" in {ctx.window[:50]}?" if ctx.window else "?"),
                            "This moves what is selected to the Trash.", core=True)
            if careful and keys in ({"cmd", "q"}, {"cmd", "w"}, {"cmd", "shift", "w"}):
                return _ask("careful", "Shall I press " + "+".join(sorted(keys)) + "?", "This closes something.")
        if {"ctrl", "alt"} <= keys and ({"delete", "del"} & keys):
            return _deny("That shortcut is reserved for the system.")
        # (a command window takes ctrl+m, ctrl+j and ctrl+o for Enter)
        if (keys & {"enter", "return"} or len(keys) == 2 and keys & {"ctrl", "control"} and keys & {"m", "j", "o"}) and _command_window(ctx):
            return _ask("risky", "Shall I press Enter in the command window?", _TYPED_THERE, core=True)
        if "v" in keys and keys & ({"cmd"} if _on_mac() else {"ctrl", "control"}) and _prompt(ctx):
            return _ask("risky", "Shall I press " + "+".join(sorted(keys)) + " in the command window?", _TYPED_THERE, core=True)
        # (they open what is selected, which has no name here; on a Mac Enter renames it)
        if careful and keys in (({"cmd", "o"}, {"cmd", "down"}) if _on_mac() else ({"enter"}, {"return"})) and _file_window(ctx):
            return _ask("careful", "Shall I press " + ("+".join(sorted(keys)) if _on_mac() else "Enter") + (f" in {ctx.window[:50]}?" if ctx.window else "?"), _MAY_START, core=True)
        if "enter" in keys or "return" in keys:
            if MESSAGING_WINDOW.search(ctx.window or ""):
                sends = "ctrl" in keys or "cmd" in keys or bool(CHAT_WINDOW.search(ctx.window or ""))   # ctrl+enter (cmd+enter on a Mac) sends mail; Enter sends a chat message
                return _ask("send", f"Shall I send this in {ctx.window[:50]}?" if sends else f"Shall I press Enter in {ctx.window[:50]}?",
                            "This sends the message." if sends else "This may send a message.", core=sends)
            if _command_title(ctx):
                return _ask("risky", "Shall I press Enter in the command window?", "This runs whatever is typed there.")
        if keys in ({"win", "r"}, {"win", "x"}):
            return _ask("risky", "Shall I open the Run box?" if "r" in keys else "Shall I open the power-user menu?", "It can start any program.")
        if keys == {"shift", "delete"}:
            return _ask("risky", "Shall I press shift+delete?", "This deletes for good, skipping the Recycle Bin.", core=True)
        if keys in ({"delete"}, {"del"}):
            return _ask("careful" if careful else "risky", "Shall I press Delete" + (f" in {ctx.window[:50]}?" if ctx.window else "?"),
                        "This deletes what is selected.", core=True)
        if careful and keys in ({"alt", "f4"}, {"ctrl", "w"}, {"ctrl", "shift", "w"}):
            return _ask("careful", "Shall I press " + "+".join(sorted(keys)) + "?", "This closes something.")
        return _allow()

    if tool == "run_command":
        command = str(args.get("command", ""))
        kind = command_kind(command)
        where = str(args.get("folder") or "")
        if OWN_ADDRESS.search(command):
            return _deny("JARVIS does not run commands that reach JARVIS itself.")
        if kind == "blocked" or where and BLOCKED_COMMAND.search(where + "/" + command):
            return _deny("JARVIS does not run commands that touch disks, saved passwords, browser profiles or the system's security.")
        far = careful and bool(re.match(r"\s*[\\/]{2}", where))
        if far and str(ctx.vault).replace("/", "\\").startswith("\\\\"):
            # (Notes on another computer: to compare the two places both would have to be called, so the words alone decide.)
            problem = _PRIVATE_FOLDER if re.search(r"(?<!\w)private(?!\w)", where + "/" + command, re.I) else None
        else:
            problem = _command_problem(command, where, ctx.vault) if ctx.vault else None
        if problem:
            return _deny(problem)
        if far:                                              # (asked before anything looks at it: that alone would call the other computer)
            return _ask("careful", "Shall I run this command?", f"In the folder {where}, which may be on another computer\n{command}", core=True)
        low = command.lower().replace("/", "\\")
        there = f"In the folder {where}\n" if where else ""        # (before the command, which may be long enough to push it out of what is shown)
        for folder, why in ((ctx.state_dir, "JARVIS's own settings"), (ctx.app_dir, "JARVIS's own program")):
            if folder and kind != "read" and (folder.lower().replace("/", "\\").rstrip("\\") in low or os.path.isabs(where) and inside(where, folder)):
                return _ask("risky", "Shall I run this command?", "It touches " + why + ".\n" + there + command, core=True)
        goes_by = careful and kind != "read" and (_names_one(command, ctx.vault) or bool(where) and acted_on(where + "/new.md", ctx.vault))
        said = there + ("JARVIS or another AI goes by what a file it names, or its folder, says.\n" if goes_by else "") + command
        if kind == "risky":
            return _ask("risky", "Shall I run this command?", said, core=goes_by or command_core(command) or careful and (starts_script(command) or _starts_here(command, where)))
        if kind == "normal" and careful:
            return _ask("careful", "Shall I run this command?", said, core=goes_by or starts_script(command) or _starts_here(command, where))
        return _allow()

    if tool in ("read_file", "write_file", "open_file"):
        path = str(args.get("path", ""))
        problem = path_problem(path, ctx.vault, ctx.state_dir)
        if problem:
            return _deny(problem)
        name = path.replace(chr(92), "/").rsplit("/", 1)[-1]
        if tool == "read_file":
            return _allow()
        if tool == "open_file":
            if RUNNABLE.search(path) or careful and re.search(r"\.(app|command|tool|pkg)$", path, re.I):
                return _ask("risky", f"Shall I run {name}?", path + "\nThis starts a program or script.", core=True)
            return _ask("careful", f"Shall I open {name}?", path) if careful else _allow()
        if inside(path, ctx.app_dir):
            return _ask("risky", "Shall I change JARVIS's own program?", path, core=True)
        if DANGEROUS_PLACE.search(path) or DANGEROUS_PLACE.search(_norm(path)):
            return _ask("risky", "Shall I write to this file?", path + "\nPrograms read this file when they start.", core=True)
        if args.get("exists") and not args.get("own"):     # (a file JARVIS itself wrote in this conversation may be rewritten)
            return _ask("risky", f"Shall I replace the file {name}?", path + "\nWhat it holds now would be lost.", core=True, edit=True)
        if careful and acted_on(path, ctx.vault):          # (what a page says must not become what an AI goes by, not even in a new file)
            return _ask("careful", f"Shall I {'change' if args.get('exists') else 'create'} the file {name}?", path + GOES_BY, core=True, edit=True)
        if careful:
            return _ask("careful", "Shall I create this file?", path, edit=True)
        return _allow()

    if tool == "send_email":
        # The account it goes from is part of the message: the owner says yes to both together.
        sender = " ".join(str(args.get("from") or "").split())[:120]
        return _ask("send", f"Send this email to {str(args.get('to', ''))[:80]} from {sender}?" if sender else
                    f"Shall I send this email to {str(args.get('to', ''))[:80]}?",
                    f"Subject: {args.get('subject', '')}\n\n{args.get('body', '')}", core=True)

    return _ask("careful" if careful else "risky", f"Shall I use {tool.replace('_', ' ')}?", redact(str(args))[:300], core=True)


# (What stands in a command window may have been typed in pieces, each judged alone: only its owner sees the whole line.)
_TYPED_THERE = "This runs whatever is typed there.\nJARVIS cannot read that line, so look at it first."
_MAY_START = "JARVIS cannot tell whether this is a program."


def _in_browser(window: str) -> bool:
    """A web page that only has such a word in its title ("install ubuntu - Google Search - Google Chrome") is no command window."""
    from jcc.voice_tools import BROWSER
    return bool(BROWSER.search(window or ""))


def _program(ctx: Context) -> str:
    return re.sub(r"\.exe$", "", str(ctx.app or "").strip().lower())


def behind(app: str, focus: str) -> str:
    """The program a key goes to: "terminal" where the cursor stands in the command line inside a program for writing code, by the name of what has the focus."""
    return "terminal" if CODE_APP.search(re.sub(r"\.exe$", "", str(app or "").strip().lower())) and TERMINAL_PART.search(str(focus or "").strip()) else app


def _prompt(ctx: Context) -> bool:
    """Whether the window has a command line: by the program behind it, and by its title only where that program isn't known."""
    app, title = _program(ctx), ctx.window or ""
    return bool(TERMINAL_APP.search(app)) if app else bool(TERMINAL_WINDOW.search(title)) and not _in_browser(title)


def _command_window(ctx: Context) -> bool:
    """A window with a command line, or one of Windows' own where Enter starts or changes something."""
    return _prompt(ctx) or _program(ctx) in ("", *SYSTEM_APPS) and bool(SYSTEM_WINDOW.search(ctx.window or "")) and not _in_browser(ctx.window)


def _command_title(ctx: Context) -> bool:
    """A page or document with such a word in its title: it may have a command line, and is a window like any other as well."""
    title = ctx.window or ""
    return not _command_window(ctx) and bool(TERMINAL_WINDOW.search(title) or SYSTEM_WINDOW.search(title))


def _file_window(ctx: Context) -> bool:
    app = _program(ctx)
    return app in ("explorer", "finder") if app else bool(FILE_WINDOW.search(ctx.window or ""))


def _starts_file(name: str, ctx: Context) -> Decision | None:
    """Opening what has this name, with a double-click or Enter, can start a program. A file window may leave out what kind of file it is, so there
    a name without its ending is asked about too. None when that is nothing to ask about."""
    files = _file_window(ctx)
    if RUNNABLE.search(name) or files and re.search(r"\.(app|command|tool|pkg)$", name, re.I):
        # (elsewhere it can be a link, or an address that ends in .com)
        return _ask("risky", f"Shall I run {name[-80:]}?", "This starts a program or script.", core=True) if files or not (_in_browser(ctx.window) or MESSAGING_WINDOW.search(ctx.window or "")) else None
    if files and not re.search(r"\.(?=\w*[a-z])\w{1,8}$", name, re.I):
        return _ask("careful", f"Shall I open {name[:80]}?" if name else "Shall I click" + (f" in {ctx.window[:50]}?" if ctx.window else " there?"), _MAY_START, core=True)
    return None


def needs_owner(decision: Decision, ctx: Context) -> bool:
    """Whether to actually stop and ask: that depends on how much the owner wants to be asked (LEVELS)."""
    if decision.verdict != CONFIRM:
        return False
    if ctx.level == "bypass":
        return False                             # the owner chose to be asked nothing (what is never done stays refused)
    if ctx.level in ("sending", "plan"):
        return decision.core
    if ctx.level == "all":
        return True
    if ctx.level == "edits" and decision.edit:
        return ctx.exposed                       # (a chat that read something from outside still asks before writing)
    return decision.kind == "careful" or ctx.confirm_risky or ctx.exposed      # in careful mode every question is asked


def marks(tool: str, args: dict) -> tuple[bool, bool]:
    """(exposed, private) the chat becomes after this tool has returned its result to the model."""
    short = tool.split("__")[-1]
    if short in ("WebSearch", "WebFetch", "read_web_page", "find_videos", "where_to_watch"):
        return True, False
    if short in ("read_file", "see_screen", "list_controls", "read_clipboard", "list_windows", "read_window", "do_steps"):
        return True, True
    if short == "camera":
        look = (args or {}).get("do") == "look"
        return look, look          # (what is in front of it is its owner's own, and may hold other people's writing)
    if short == "find_files":
        return False, True
    if short == "site_read":
        return True, False         # (a site holds other people's writing too: comments, reviews, product questions)
    if short == "run_command":
        return reads_content(str((args or {}).get("command", ""))), True
    if short == "list_projects":
        return False, True
    if short in ("use_accounts", "use_outlook"):
        return True, True  # emails and invitations are other people's writing, and the owner's own business
    if short == "connector" or (tool.startswith("mcp__") and not tool.startswith("mcp__jarvis__")):
        return True, True  # a connector the owner added: its output is outside content
    return False, False
