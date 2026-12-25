<#
.SYNOPSIS
Installs JARVIS for the current Windows user. No administrator rights are needed.

.DESCRIPTION
What it does, in order:
  1. Finds Python 3.11 or newer (py -3, then python). If there is none it says so and, unless -Quiet, offers to
     install Python 3.12 with winget. It never downloads an installer by itself.
  2. Unpacks what is big (JARVIS's own Python, the program that shows its window) beside what is there. Until that is
     done nothing has changed, and a JARVIS that is open stays open.
  3. Copies the app's files into -InstallDir. Run again over an existing install, it upgrades it: config\local.toml
     and every other file the installer did not put there are kept.
  4. Writes ".python" in the install folder: one line, the full path of pythonw.exe.
  5. Runs "python -m jcc.firstrun" to set up the notes vault (JARVIS's own, or the folder named with -Vault).
  6. Makes "JARVIS" shortcuts to the program that shows its window, in runtime\desktop (Desktop and
     Start menu, or -ShortcutDir).
  7. With -InstallObsidian installs Obsidian (winget, or opens its download page), and starts JARVIS at sign-in (-Autostart).
  8. Writes uninstall.ps1 into the install folder.
If it stops half-way, a first install is taken away again; with -Progress, a JARVIS that was there is put back.

.EXAMPLE
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1 -Quiet -Vault "D:\Notes\JARVIS"
#>
[CmdletBinding()]
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'Programs\JARVIS'),
    [string]$Vault = '',
    [string]$ShortcutDir = '',
    [switch]$NoShortcuts,
    [switch]$InstallObsidian,
    [switch]$NoObsidian,
    [switch]$Autostart,
    [switch]$Quiet,
    [string]$Source = '',
    [string]$Python = '',
    [switch]$Friendly,
    [switch]$Progress
)
# -Friendly is how JARVIS-Setup.exe runs it: no questions (notes in JARVIS's own vault, no Obsidian), JARVIS
# listed in Settings > Apps so it can be removed from there, a running JARVIS restarted, and JARVIS opened at the end.
# -Progress adds lines for the program that shows the installing (setup.cs), each starting with "@@".
if ($Friendly) {
    $Quiet = $true; $NoObsidian = $true          # (start at sign-in is decided below, once it is known whether this is an update)
    try { Start-Transcript -Path (Join-Path $env:TEMP 'jarvis-install.log') -Force | Out-Null } catch { }
}

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2

function Find-Installed {
    # The JARVIS this installer made before, wherever it is: the one Settings > Apps lists, else the one answering on its
    # port, else the one a JARVIS shortcut starts. Only a folder the installer made (its list of files is there) counts:
    # a developer's own copy is never written over.
    $made = { param($folder) $folder -and (Test-Path -LiteralPath (Join-Path $folder 'jcc\__init__.py')) -and (Test-Path -LiteralPath (Join-Path $folder '.jarvis-files')) }
    $key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\JARVIS'
    if (Test-Path $key) {
        $entry = Get-ItemProperty -Path $key -ErrorAction SilentlyContinue
        if ($entry -and ($entry.PSObject.Properties.Name -contains 'InstallLocation') -and (& $made ([string]$entry.InstallLocation))) { return [string]$entry.InstallLocation }
    }
    try {
        foreach ($owner in @(Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction Stop | ForEach-Object { $_.OwningProcess })) {
            $exe = [string](Get-CimInstance Win32_Process -Filter "ProcessId=$owner" -ErrorAction SilentlyContinue).ExecutablePath
            $folder = $exe
            for ($i = 0; $i -lt 5 -and $folder; $i++) {
                $folder = Split-Path -Parent $folder
                if (& $made $folder) { return $folder }
            }
        }
    } catch { }
    try {
        $shell = New-Object -ComObject WScript.Shell
        foreach ($place in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Startup'))) {
            foreach ($link in @(Get-ChildItem -LiteralPath $place -Filter 'JARVIS*.lnk' -ErrorAction SilentlyContinue)) {
                $folder = [string]$shell.CreateShortcut($link.FullName).WorkingDirectory
                if (& $made $folder) { return $folder }
            }
        }
    } catch { }
    return ''
}

if ($Friendly -and -not $PSBoundParameters.ContainsKey('InstallDir')) {
    # Running Setup again updates the JARVIS that is there; it never installs a second one.
    $there = Find-Installed
    if ($there) { $InstallDir = $there }
}
if ($Friendly -and -not $PSBoundParameters.ContainsKey('Autostart')) {
    # JARVIS starts at sign-in only when its owner turned that on (the tray icon's "Start JARVIS at sign-in"): a first
    # install never adds it, and Setup run again keeps whatever the owner chose.
    $startupFolder = if ($ShortcutDir) { $ShortcutDir } else { [Environment]::GetFolderPath('Startup') }
    $isUpdate = Test-Path -LiteralPath (Join-Path $InstallDir '.jarvis-files')
    $Autostart = $isUpdate -and (Test-Path -LiteralPath (Join-Path $startupFolder 'JARVIS (background).lnk'))
}

# Files and folders that are never copied into the install folder: the person's own settings, the build and test
# material, and the owner's own deployment tool. Paths are relative to the source folder, with backslashes.
$NeverCopied = @('runtime', '.git', '.github', '.claude', 'tests', 'installer', 'website', 'dist', 'LEDGER.md',
                 'scripts\deploy.py', 'config\local.toml', '.python', '.jarvis-files', '.shortcuts',
                 'install.ps1', 'uninstall.ps1', 'setup.cmd', 'jarvis.ico')

function Say([string]$Text) { Write-Host $Text }

function Tell([string]$What, [string]$Value) {
    # For JARVIS-Setup.exe's window: "@@at 40", "@@now Copying JARVIS", "@@changing" (from here on it cannot be stopped) ...
    if ($Progress) { Write-Host "@@$What $Value" }
}

function Ask-YesNo([string]$Question, [bool]$Default) {
    if ($Quiet) { return $Default }
    $hint = if ($Default) { '[Y/n]' } else { '[y/N]' }
    $answer = Read-Host "$Question $hint"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $Default }
    return $answer.Trim().ToLower().StartsWith('y')
}

function Find-Source {
    # The app's files sit beside this script in the downloaded package. Run from a copy of the repository, the
    # script is in installer\windows and the app is two folders up.
    if ($Source) { return (Resolve-Path -LiteralPath $Source).Path }
    foreach ($candidate in @($PSScriptRoot, (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)))) {
        if ($candidate -and (Test-Path -LiteralPath (Join-Path $candidate 'jcc\__init__.py'))) { return $candidate }
    }
    throw 'Could not find the JARVIS app files (a "jcc" folder) beside this script. Use -Source to say where they are.'
}

function Test-Python([string[]]$Command) {
    # Returns the full path of python.exe when the command is Python 3.11 or newer, otherwise $null. The Microsoft
    # Store's "python" placeholder only prints a message, so anything that does not answer exactly is skipped.
    try {
        $exe = $Command[0]
        $rest = @()
        if ($Command.Count -gt 1) { $rest = $Command[1..($Command.Count - 1)] }
        $out = & $exe @rest -c 'import sys; print(sys.version_info >= (3, 11)); print(sys.executable)' 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $lines = @($out)
        if ($lines.Count -ge 2 -and $lines[0].Trim() -eq 'True' -and (Test-Path -LiteralPath $lines[1].Trim())) {
            return $lines[1].Trim()
        }
    } catch { }
    return $null
}

function Find-Python {
    if ($Python) {
        $found = Test-Python @($Python)
        if (-not $found) { throw "The Python given with -Python ($Python) is not Python 3.11 or newer." }
        return $found
    }
    foreach ($command in @(@('py', '-3'), @('python'), @('python3'))) {
        if (Get-Command $command[0] -ErrorAction SilentlyContinue) {
            $found = Test-Python $command
            if ($found) { return $found }
        }
    }
    return $null
}

function Refresh-Path {
    # A program winget has just installed is on the PATH saved for new windows, not yet on this one's.
    $machine = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $user = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$machine;$user"
}

function Get-FirstLine([string]$File) {
    # Which Python and which window program this is: one line, the same in the package and in what was unpacked from it.
    if (Test-Path -LiteralPath $File) { return [string](Get-Content -LiteralPath $File | Select-Object -First 1) }
    return ''
}

function Get-RelativeFiles([string]$Root) {
    # (Folders that are never copied are not even looked into: runtime alone holds thousands of files.)
    $rootFull = (Resolve-Path -LiteralPath $Root).Path.TrimEnd('\')
    $never = @{}
    foreach ($name in $NeverCopied) { $never[$name] = $true }
    foreach ($top in [IO.Directory]::GetFileSystemEntries($rootFull)) {
        if ($never.ContainsKey([IO.Path]::GetFileName($top))) { continue }
        $found = if ([IO.Directory]::Exists($top)) { [IO.Directory]::GetFiles($top, '*', 'AllDirectories') } else { @($top) }
        foreach ($file in $found) {
            $relative = $file.Substring($rootFull.Length + 1)
            if ($never.ContainsKey($relative) -or $relative.EndsWith('.pyc') -or $relative -match '(^|\\)__pycache__\\') { continue }
            $relative
        }
    }
}

function Write-TextFile([string]$Path, [string]$Text) {
    # No byte-order mark: launch-app.vbs and jcc.cmd read these files as plain text.
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding($false)))
}

function New-Shortcut([string]$Path, [string]$Target, [string]$Arguments, [string]$WorkDir, [string]$Icon) {
    $shell = New-Object -ComObject WScript.Shell
    $link = $shell.CreateShortcut($Path)
    $link.TargetPath = $Target
    $link.Arguments = $Arguments
    $link.WorkingDirectory = $WorkDir
    $link.Description = 'JARVIS: your assistant and your notes'
    if ($Icon -and (Test-Path -LiteralPath $Icon)) { $link.IconLocation = "$Icon,0" }
    $link.Save()
}

function Assert-Space([string]$Folder, [int]$NeedMB) {
    # Enough room on the drive for the app (and its own Python), or a plain message saying how much is missing.
    $root = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Folder))
    try { $free = (New-Object IO.DriveInfo $root).AvailableFreeSpace } catch { return }
    if ($free -lt [int64]$NeedMB * 1MB) {
        Tell 'space' ("{0} {1}" -f ($NeedMB - [math]::Floor($free / 1MB)), $root.TrimEnd('\'))
        throw ("JARVIS needs about $NeedMB MB free on $root, and there is only {0} MB. Free some space (for example, empty the Recycle Bin), then run Setup again." -f [math]::Round($free / 1MB))
    }
}

function Stop-RunningJarvis([string]$Folder) {
    # A JARVIS running from this folder is stopped before its files are replaced (and opened again at the end).
    # With -Friendly (a person upgrading the JARVIS they use), the one answering on its usual port is stopped too.
    $stopped = $false
    $prefix = $Folder.TrimEnd('\') + '\'
    $owners = @()
    if ($Friendly) {
        try { $owners = @(Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction Stop | ForEach-Object { $_.OwningProcess }) } catch { }
    }
    $all = @(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue)
    # The processes that started this installer (JARVIS's update helper, which runs on JARVIS's own Python in this
    # folder) are never stopped: the update would be cut off half-way.
    $spared = @{}
    $id = $PID
    for ($i = 0; $i -lt 16 -and $id; $i++) {
        $spared[[int]$id] = $true
        $parent = $all | Where-Object { $_.ProcessId -eq $id } | Select-Object -First 1
        $id = if ($parent) { [int]$parent.ParentProcessId } else { 0 }
    }
    foreach ($process in $all) {
        if ($spared.ContainsKey([int]$process.ProcessId)) { continue }
        $exe = [string]$process.ExecutablePath
        $mine = $exe -and $exe.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)
        $ours = ($owners -contains $process.ProcessId) -and ([string]$process.CommandLine -match 'jcc')
        if ($mine -or $ours) {
            try { Stop-Process -Id $process.ProcessId -Force -ErrorAction Stop; $stopped = $true } catch { }
        }
    }
    if ($stopped) { Start-Sleep -Seconds 2 }
    return $stopped
}

function Move-Folder([string]$From, [string]$To) {
    # A folder just unpacked is still being looked at by the antivirus for a moment, and a JARVIS opened just now takes a
    # moment to see that it is being updated and to close again: tried for ten seconds.
    for ($try = 0; ; $try++) {
        try { [IO.Directory]::Move($From, $To); return }
        catch { if ($try -ge 40) { throw }; Start-Sleep -Milliseconds 250 }
    }
}

function Remove-Leftovers([string]$Folder) {
    # What an install that did not finish left behind, and the versions before.
    if (-not (Test-Path -LiteralPath $Folder)) { return }
    foreach ($pattern in @('python.new*', 'desktop.new*', 'python.old-*', 'desktop.old-*')) {
        foreach ($old in @(Get-ChildItem -LiteralPath $Folder -Directory -Filter $pattern -ErrorAction SilentlyContinue)) {
            try { Remove-Item -LiteralPath $old.FullName -Recurse -Force -ErrorAction Stop } catch { }
        }
    }
}

function Expand-Runtime([string]$From, [string]$To) {
    # JARVIS's own Python, unpacked beside the one in place. Returns '' when the one in place is this one already.
    $want = Get-FirstLine (Join-Path $From 'runtime\VERSION')
    $home_ = Join-Path $To 'runtime'
    $target = Join-Path $home_ 'python'
    if ($want -and (Get-FirstLine (Join-Path $target '.jarvis-runtime')) -eq $want -and (Test-Path -LiteralPath (Join-Path $target 'pythonw.exe'))) {
        Say "JARVIS's own Python ($want) is already in place."
        return ''
    }
    Say "Unpacking JARVIS's own Python ($want); nothing else needs to be installed..."
    New-Item -ItemType Directory -Force -Path $home_ | Out-Null
    $fresh = Join-Path $home_ 'python.new'
    $ready = Join-Path $From 'runtime\python'                    # (JARVIS-Setup.exe has unpacked it already, on several cores)
    if (Test-Path -LiteralPath $ready) {
        try { [IO.Directory]::Move($ready, $fresh) } catch { Copy-Item -LiteralPath $ready -Destination $fresh -Recurse -Force }   # (another drive)
    } else {
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        [IO.Compression.ZipFile]::ExtractToDirectory((Join-Path $From 'runtime\python.zip'), $fresh)
    }
    Write-TextFile (Join-Path $fresh '.jarvis-runtime') ($want + "`r`n")
    return $fresh
}

function Expand-Desktop([string]$From, [string]$To, [string]$PythonExe) {
    # The program that shows JARVIS's window (installer/desktop_runtime.py), unpacked beside the one in place. Returns ''
    # when the one in place is this one already, or when it cannot be unpacked: JARVIS still works then, and its page opens
    # in a window of Edge.
    $archive = Join-Path $From 'runtime\desktop.pack'
    if (-not (Test-Path -LiteralPath $archive)) { return '' }
    $want = Get-FirstLine (Join-Path $From 'runtime\DESKTOP')
    $target = Join-Path $To 'runtime\desktop'
    if ($want -and (Get-FirstLine (Join-Path $target 'resources\jarvis-desktop')) -eq $want -and (Test-Path -LiteralPath (Join-Path $target 'JARVIS.exe'))) {
        Say "JARVIS's window program is already in place."
        return ''
    }
    Say "Unpacking JARVIS's window program..."
    $fresh = Join-Path $To 'runtime\desktop.new'
    try {
        $unpacker = Join-Path $From 'runtime\unpack.py'
        if ($Progress) { & $PythonExe -I $unpacker $archive $fresh --progress | ForEach-Object { Tell 'at' ([int](30 + 0.4 * [int]$_)) } }
        else { & $PythonExe -I $unpacker $archive $fresh | Out-Null }
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $fresh 'JARVIS.exe'))) { throw 'it could not be unpacked' }
        return $fresh
    } catch {
        Say "JARVIS's window program was not put in place ($($_.Exception.Message)). JARVIS works without it, in a window of Edge; run Setup again to add it."
        Remove-Item -LiteralPath $fresh -Recurse -Force -ErrorAction SilentlyContinue
        return ''
    }
}

function Switch-Folder([string]$Fresh, [string]$Name) {
    # The unpacked folder takes the place of the one before. If that one is in use (an update's helper runs on JARVIS's
    # own Python), it is kept: it still works, and the new one goes in next time.
    $target = Join-Path (Split-Path -Parent $Fresh) $Name
    if (Test-Path -LiteralPath $target) {
        $old = $target + '.old-' + [DateTime]::Now.Ticks
        try { [IO.Directory]::Move($target, $old) }
        catch {
            Remove-Item -LiteralPath $Fresh -Recurse -Force -ErrorAction SilentlyContinue
            Say "The $Name JARVIS has is in use, so it is kept for now."
            return
        }
        $script:Undo.Folders += , @($target, $old)
    }
    Move-Folder $Fresh $target
}

function Undo-Install {
    # It stopped half-way. A first install is taken away again; with -Progress, the JARVIS that was there is put back
    # (JARVIS's own updates do that themselves: jcc/update_helper.py).
    if (-not $script:Undo.Folder) { return }
    if (-not $script:Undo.Upgrade) {
        foreach ($link in $script:Undo.Links) { Remove-Item -LiteralPath $link -Force -ErrorAction SilentlyContinue }
        Remove-Item -LiteralPath $script:Undo.Folder -Recurse -Force -ErrorAction SilentlyContinue
        return
    }
    foreach ($pair in $script:Undo.Folders) {
        try {
            if (Test-Path -LiteralPath $pair[0]) { [IO.Directory]::Move($pair[0], $pair[0] + '.new-' + [DateTime]::Now.Ticks) }
            [IO.Directory]::Move($pair[1], $pair[0])
        } catch { }
    }
    if ($script:Undo.Backup) {
        foreach ($name in $script:Undo.Added) { Remove-Item -LiteralPath (Join-Path $script:Undo.Folder $name) -Force -ErrorAction SilentlyContinue }
        Copy-Item -Path (Join-Path $script:Undo.Backup '*') -Destination $script:Undo.Folder -Recurse -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $script:Undo.Backup -Recurse -Force -ErrorAction SilentlyContinue
    }
    Remove-Leftovers (Join-Path $script:Undo.Folder 'runtime')
    $program = Join-Path $script:Undo.Folder 'runtime\python\pythonw.exe'
    if ($script:Undo.Restart -and (Test-Path -LiteralPath $program)) { Start-Process -FilePath $program -ArgumentList '-m', 'jcc.desktop' -WorkingDirectory $script:Undo.Folder }
}

# What there is to undo if it stops half-way.
$script:Undo = @{ Folder = ''; Upgrade = $false; Folders = @(); Links = @(); Added = @(); Backup = ''; Restart = $false }
trap {
    Tell 'problem' ($_.Exception.Message -replace ' \(see the message above\)', '' -replace '\s+', ' ')
    Undo-Install
    if ($Friendly) { Write-Host "JARVIS was not installed: $($_.Exception.Message)"; try { Stop-Transcript | Out-Null } catch { } }
    break
}

# ------------------------------------------------------------------------------------------------------- Python
Say 'Installing JARVIS for this Windows user (no administrator rights needed).'
$sourceDir = Find-Source
$bundled = (-not $Python) -and ((Test-Path -LiteralPath (Join-Path $sourceDir 'runtime\python.zip')) -or (Test-Path -LiteralPath (Join-Path $sourceDir 'runtime\python')))
$pythonExe = if ($bundled) { 'bundled' } else { Find-Python }
if (-not $pythonExe) {
    Say 'JARVIS needs Python 3.11 or newer, and none was found on this PC.'
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget -and -not $Quiet -and (Ask-YesNo 'Install Python 3.12 now with winget (Windows'' own package manager)?' $true)) {
        & winget install --id Python.Python.3.12 -e --source winget
        Refresh-Path
        $pythonExe = Find-Python
    }
    if (-not $pythonExe) {
        Say 'Please install Python 3.11 or newer from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),'
        Say 'or run:  winget install --id Python.Python.3.12 -e'
        Say 'Then run this installer again.'
        exit 1
    }
}
# ------------------------------------------------------------------------------------------------ what is big, first
$InstallDir = [IO.Path]::GetFullPath($InstallDir)
# One installer at a time in this folder. Up to 1.3.1, opening JARVIS during an update could begin a second one, and the
# two could spoil each other's work. The second waits, and leaves what the first has just put in place alone.
$turnName = $InstallDir.TrimEnd('\').ToLowerInvariant() -replace '[^a-z0-9]', '-'
$turnName = 'jarvis-install-' + $turnName.Substring([Math]::Max(0, $turnName.Length - 80))
$turnDone = Join-Path $env:TEMP ($turnName + '.done')
$script:Turn = New-Object Threading.Mutex($false, ('Local\' + $turnName))
$waited = $false
try {
    if (-not $script:Turn.WaitOne(0)) {
        $waited = $true
        Say 'Another installer is at work in this folder, so this one waits for it.'
        $null = $script:Turn.WaitOne(600000)
    }
} catch [Threading.AbandonedMutexException] { }      # (the other one was cut off: it is this one's turn)
$new = Get-FirstLine (Join-Path $sourceDir 'VERSION')
if ($waited -and $Quiet -and -not $Friendly -and $new -and (Get-FirstLine $turnDone) -eq $new -and (Get-FirstLine (Join-Path $InstallDir 'VERSION')) -eq $new) {
    Say "The other installer has just put JARVIS $new in place, so there is nothing left to do."
    exit 0
}
Remove-Item -LiteralPath $turnDone -Force -ErrorAction SilentlyContinue
$upgrade = Test-Path -LiteralPath (Join-Path $InstallDir 'jcc\__init__.py')
Remove-Leftovers (Join-Path $InstallDir 'runtime')
if ((Test-Path -LiteralPath $InstallDir) -and -not $upgrade) {
    # (An install that was cut off, by the power going for instance, leaves an empty runtime folder: that is no reason to stop.)
    foreach ($inside in @(Get-ChildItem -LiteralPath $InstallDir -Force)) {
        if ($inside.Name -ne 'runtime' -or (Get-ChildItem -LiteralPath $inside.FullName -Force | Select-Object -First 1)) {
            if ($Progress) { throw "The folder $InstallDir already has other files in it. Move them somewhere else, then try again." }
            throw "The folder $InstallDir already has other files in it and is not a JARVIS install. Choose an empty folder with -InstallDir."
        }
    }
}
if ($upgrade) { Tell 'updating' $InstallDir } else { Tell 'folder' $InstallDir }
$need = if ($bundled) { 250 } else { 60 }
$mark = Get-FirstLine (Join-Path $sourceDir 'runtime\DESKTOP')
if ($mark -and $mark -ne (Get-FirstLine (Join-Path $InstallDir 'runtime\desktop\resources\jarvis-desktop'))) { $need += 450 }
Assert-Space $InstallDir $need
$script:Undo.Upgrade = $upgrade
$script:Undo.Folder = $InstallDir
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$newPython = ''
if ($bundled) {
    $newPython = Expand-Runtime $sourceDir $InstallDir
    $pythonExe = Join-Path $InstallDir 'runtime\python\python.exe'
}
Tell 'at' 30
Tell 'now' 'Unpacking the window'
$newDesktop = Expand-Desktop $sourceDir $InstallDir $(if ($newPython) { Join-Path $newPython 'python.exe' } else { $pythonExe })

# ---------------------------------------------------------------------------------------------------- the files
Tell 'changing' ''
Tell 'at' 70
Tell 'now' 'Copying JARVIS'
$restart = Stop-RunningJarvis $InstallDir
$script:Undo.Restart = $restart
$sameFolder = ([IO.Path]::GetFullPath($sourceDir).TrimEnd('\')) -ieq $InstallDir.TrimEnd('\')
$manifestPath = Join-Path $InstallDir '.jarvis-files'
$shipped = @(Get-RelativeFiles $sourceDir)
if (-not $sameFolder) {
    if ($upgrade -and $Progress) {
        # The version before, kept until this one is in place.
        $before = Join-Path $env:TEMP ('jarvis-before-' + [DateTime]::Now.Ticks)
        $script:Undo.Added = @($shipped | Where-Object { -not [IO.File]::Exists((Join-Path $InstallDir $_)) })
        foreach ($relative in @($shipped + @(Get-Content -LiteralPath $manifestPath -ErrorAction SilentlyContinue) + @('.jarvis-files', '.python', '.shortcuts', 'uninstall.ps1') | Select-Object -Unique)) {
            if (-not $relative -or $relative.Contains('..') -or [IO.Path]::IsPathRooted($relative)) { continue }
            $there = Join-Path $InstallDir $relative
            if (-not [IO.File]::Exists($there)) { continue }
            $kept = Join-Path $before $relative
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($kept)) | Out-Null
            [IO.File]::Copy($there, $kept, $true)
        }
        $script:Undo.Backup = $before
    }
    foreach ($relative in $shipped) {
        $target = Join-Path $InstallDir $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target)) | Out-Null
        [IO.File]::Copy((Join-Path $sourceDir $relative), $target, $true)
    }
    # A file an earlier version shipped and this one does not would otherwise linger and could still be imported.
    # Only files named in the earlier list are removed: anything the person added is never touched.
    if (Test-Path -LiteralPath $manifestPath) {
        $now = @{}
        foreach ($relative in $shipped) { $now[$relative.ToLower()] = $true }
        foreach ($old in (Get-Content -LiteralPath $manifestPath)) {
            $old = $old.Trim()
            if (-not $old -or $now.ContainsKey($old.ToLower()) -or $old.Contains('..') -or [IO.Path]::IsPathRooted($old)) { continue }
            $stale = Join-Path $InstallDir $old
            if (Test-Path -LiteralPath $stale -PathType Leaf) { Remove-Item -LiteralPath $stale -Force }
        }
    }
    Write-TextFile $manifestPath (($shipped -join "`r`n") + "`r`n")
    $uninstaller = @((Join-Path $PSScriptRoot 'uninstall.ps1'), (Join-Path $sourceDir 'installer\windows\uninstall.ps1')) |
        Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $uninstaller) { throw 'uninstall.ps1 is missing from the installer package.' }
    Copy-Item -LiteralPath $uninstaller -Destination (Join-Path $InstallDir 'uninstall.ps1') -Force
}
if ($upgrade) { Say "Upgraded the app in $InstallDir (your settings, chats and your own files were kept)." }
else { Say "Copied the app to $InstallDir." }
if ($newPython) { Switch-Folder $newPython 'python' }
if ($newDesktop) { Switch-Folder $newDesktop 'desktop' }
$pythonw = Join-Path (Split-Path -Parent $pythonExe) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) { $pythonw = $pythonExe }
Say "Using Python: $pythonExe"
Tell 'at' 82
Tell 'now' 'Adding JARVIS to your apps'
Write-TextFile (Join-Path $InstallDir '.python') ($pythonw + "`r`n")

# --------------------------------------------------------------------------------------------------- the vault
# Without -Vault: the one that is in use, or on a first install JARVIS's own, beside its data. It needs no other program.
$firstrun = @('-m', 'jcc.firstrun', '--app-dir', $InstallDir, '--yes')
if ($Vault) {
    $firstrun += @('--vault', $Vault)
}
if ($Quiet -or -not $Vault) { $firstrun += '--no-open' }
Push-Location -LiteralPath $InstallDir
try {
    & $pythonExe @firstrun
    if ($LASTEXITCODE -ne 0) { throw 'Setting up your notes did not finish (see the message above).' }
} finally { Pop-Location }

# ------------------------------------------------------------------------------------------- icon and shortcuts
$icon = Join-Path $InstallDir 'jarvis.ico'
$drawn = Join-Path $sourceDir 'runtime\jarvis.ico'
if (Test-Path -LiteralPath $drawn) { Copy-Item -LiteralPath $drawn -Destination $icon -Force }
else {
    Push-Location -LiteralPath $InstallDir
    try {
        # (No quotes inside the Python code: Windows PowerShell 5.1 drops inner double quotes when it starts a program.)
        & $pythonExe -c 'import sys, pathlib; from jcc.tray import icon_bytes; pathlib.Path(sys.argv[1]).write_bytes(icon_bytes(48))' $icon 2>$null
        if ($LASTEXITCODE -ne 0) { $icon = '' }
    } catch { $icon = '' } finally { Pop-Location }
}

# JARVIS opens from its own program where that is in place, and through Python (which finds a browser for it) otherwise.
$opens = Join-Path $InstallDir 'runtime\desktop\JARVIS.exe'
$opensWith = ''
if (-not (Test-Path -LiteralPath $opens)) { $opens = $pythonw; $opensWith = '-m jcc.desktop' }
$made = @()
if (-not $NoShortcuts) {
    $places = if ($ShortcutDir) { @($ShortcutDir) } else { @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs')) }
    foreach ($place in $places) {
        New-Item -ItemType Directory -Force -Path $place | Out-Null
        $link = Join-Path $place 'JARVIS.lnk'
        if (-not (Test-Path -LiteralPath $link)) { $script:Undo.Links += $link }
        New-Shortcut $link $opens $opensWith $InstallDir $icon
        $made += $link
        Say "Made a JARVIS shortcut in $place"
    }
}
if ($Autostart) {
    $startup = if ($ShortcutDir) { $ShortcutDir } else { [Environment]::GetFolderPath('Startup') }
    $link = Join-Path $startup 'JARVIS (background).lnk'
    New-Shortcut $link $pythonw '-m jcc.desktop --background' $InstallDir $icon
    $made += $link
    Say 'JARVIS will start in the background when you sign in to Windows.'
}
# The uninstaller removes exactly these shortcuts. Earlier ones are kept in the list until it runs.
$shortcutList = Join-Path $InstallDir '.shortcuts'
$known = @()
if (Test-Path -LiteralPath $shortcutList) { $known = @(Get-Content -LiteralPath $shortcutList | Where-Object { $_.Trim() }) }
$all = @($known + $made | Select-Object -Unique)
# An update makes no shortcuts, but the ones an earlier version made, and that are still as it made them, open JARVIS the
# way this version does: the program itself, so that what is pinned and what is running are one icon in the taskbar.
if (-not $opensWith) {
    $shell = New-Object -ComObject WScript.Shell
    foreach ($old in $known) {
        if ((Split-Path -Leaf $old) -ne 'JARVIS.lnk' -or -not (Test-Path -LiteralPath $old -PathType Leaf)) { continue }
        $link = $shell.CreateShortcut($old)
        if ($link.Arguments.Trim() -ne '-m jcc.desktop' -or -not $link.TargetPath.StartsWith($InstallDir.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) { continue }
        try { New-Shortcut $old $opens '' $InstallDir $icon } catch { }
    }
}
Write-TextFile $shortcutList (($all -join "`r`n") + "`r`n")

# ------------------------------------------------------------------------------------------------------ Obsidian
# Only when asked for: JARVIS shows and changes your notes itself.
if ($InstallObsidian -and -not $NoObsidian) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        & winget install --id Obsidian.Obsidian -e --source winget
    } else {
        Say 'winget is not available here, so the Obsidian download page is opening instead.'
        Start-Process 'https://obsidian.md/download'
    }
}

# ------------------------------------------------------------------------------------- Settings > Apps, and go
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\JARVIS'
$listed = $false
if (Test-Path $key) {
    $entry = Get-ItemProperty -Path $key -ErrorAction SilentlyContinue
    if ($entry -and ($entry.PSObject.Properties.Name -contains 'InstallLocation')) { $listed = ([string]$entry.InstallLocation -eq $InstallDir) }
}
if ($Friendly -or $listed) {
    # Listed in Settings > Apps (for this user only, no administrator rights), so it can be removed from there. An update
    # of a copy listed there (JARVIS's own update helper) brings its version up to date.
    $version = (Get-Content -LiteralPath (Join-Path $InstallDir 'VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)
    New-Item -Path $key -Force | Out-Null
    $values = @{ DisplayName = 'JARVIS'; DisplayVersion = [string]$version; Publisher = 'JARVIS (open source)'; InstallLocation = $InstallDir
                 DisplayIcon = $icon; NoModify = 1; NoRepair = 1
                 UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $InstallDir 'uninstall.ps1')`"" }
    foreach ($name in $values.Keys) {
        $kind = if ($values[$name] -is [int]) { 'DWord' } else { 'String' }
        New-ItemProperty -Path $key -Name $name -Value $values[$name] -PropertyType $kind -Force | Out-Null
    }
}

# In place: from here on there is nothing to undo.
if ($script:Undo.Backup) { Remove-Item -LiteralPath $script:Undo.Backup -Recurse -Force -ErrorAction SilentlyContinue }
$script:Undo.Folder = ''
Remove-Leftovers (Join-Path $InstallDir 'runtime')
try { Write-TextFile $turnDone ($new + "`r`n") } catch { }
Tell 'at' 95
Say ''
Say 'JARVIS is installed.'
Say "  App:          $InstallDir"
Say "  Uninstaller:  Settings > Apps > JARVIS (or $(Join-Path $InstallDir 'uninstall.ps1'))"
if ($Friendly) {
    Say ''
    Tell 'now' 'Opening JARVIS'
    Say 'Opening JARVIS now. Next time, open it from the JARVIS icon on your desktop or in the Start menu.'
    Start-Process -FilePath $pythonw -ArgumentList '-m', 'jcc.desktop' -WorkingDirectory $InstallDir
} else {
    Say '  Start it from the JARVIS shortcut, or run:'
    Say "    `"$pythonw`" -m jcc.desktop   (in $InstallDir)"
}
if ($Friendly) { try { Stop-Transcript | Out-Null } catch { } }      # (the report ends cleanly)
exit 0
