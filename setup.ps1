# Thoughtborne installer (setup.ps1) -- issue #76.
#
# ASCII-only, saved without a BOM. This is a hard invariant, not style: the
# script ships as a GitHub *release asset*, which GitHub serves without a
# charset. Windows PowerShell 5.1's  irm ... | iex  then decodes the bytes as
# Latin-1, so any non-ASCII byte or a UTF-8 BOM would corrupt the string before
# iex ever parses it. ASCII is byte-identical in Latin-1 and UTF-8, so it passes
# through untouched. Keep every character in this file 7-bit ASCII: plain quotes
# and hyphens only, no typographic dashes or quotes, no box-drawing glyphs.
#
# No admin at any point. Idempotent. Never deletes or overwrites without a
# Thoughtborne fingerprint. Never touches user data. Never collects secrets --
# the settings app is the only config writer (respects D-002). iex-safe: on the
# piped  irm | iex  lane the body only unwinds with `return` and sets LASTEXITCODE
# -- a bare `exit` there would close the user's whole PowerShell session. The one
# `exit` is gated behind THOUGHTBORNE_FROM_BAT, which only setup.bat (the -File
# lane, never the pipe) sets, to hand a real exit code back to that wrapper.

# -Zip: the local-ZIP lane (#306) as a plain parameter (#322). The env form
# (THOUGHTBORNE_ZIP) stays, but a nested  powershell -Command '...'  handover
# loses it on Windows PowerShell 5.1, whose native-argument re-quoting drops
# embedded double quotes -- and an UNSET variable is, by the set-means-set
# design, a normal release install, so the slip is silent. A parameter passed
# via  -File  is a plain argument with no nested quoting to go wrong; the same
# literal command line works in PowerShell 5.1, pwsh, cmd and a WSL bash.
param([switch]$DryRun, [string]$Zip)

# --- Preamble (runs before any nested fetch) -------------------------------

$ProgressPreference = 'SilentlyContinue'

# Process-scope execution-policy bypass. Redundant on the cmd/ZIP lanes (which
# already pass -ExecutionPolicy Bypass), load-bearing on the bare native-
# PowerShell one-liner on a fresh Restricted client, where the nested uv
# installer's own policy self-check must clear. The swallow matters on managed
# devices: a GPO MachinePolicy overrides Process scope and Set-ExecutionPolicy
# then emits a non-terminating error -- ignore it so the run fails later at uv's
# clear policy message, not at a noisy first line.
try { Set-ExecutionPolicy -Scope Process Bypass -Force -ErrorAction SilentlyContinue } catch { }

# User data: never copied over, never deleted. Belt-and-suspenders -- the
# curated release ZIP never carries these names anyway (they are gitignored) --
# but wired so a future stale-file clean can reuse the same list.
# DENYLIST-BEGIN
$DataDenylist = @(
    '.env',
    '.env.local',         # anticipated local override (matches the repo .gitignore)
    '.env.*.local',       # e.g. .env.dev.local (NOT .env* -- that would eat .env.example)
    'personal_settings.json',
    'personal_settings.backup-*.json',  # D-026 backup-before-loss copies, user data
    'runtime_state.json', # tool-written runtime state (last selected engine, #193)
    'history',            # dir, recursive (recordings + transcripts)
    'voice_archive',      # legacy pre-#50 archive
    'text_archive',       # legacy pre-#50 archive
    'thoughtborne.log*',  # active log + rotated .log.1/.2/.3
    '.venv'               # rebuildable by uv sync; protected to save the resync
)
# DENYLIST-END

# --- Helpers ---------------------------------------------------------------

function Optimize-SecurityProtocol {
    # Gated TLS bump (Scoop's form). .NET 4.7+ exposes a 'SystemDefault' protocol
    # that lets the OS choose the best available (TLS 1.3 on Win11); leave it
    # alone when already selected. Only when it is not -- older frameworks or a
    # pinned value -- fall back to enabling TLS 1.2/1.1/1.0 explicitly. Never a
    # blind pin to 1.2, which would exclude TLS 1.3.
    $names = [System.Enum]::GetNames([System.Net.SecurityProtocolType])
    $current = [System.Net.ServicePointManager]::SecurityProtocol.ToString()
    if (($names -contains 'SystemDefault') -and ($current -eq 'SystemDefault')) {
        return
    }
    [System.Net.ServicePointManager]::SecurityProtocol = 3072 -bor 768 -bor 192
}

function Test-DenylistMatch {
    param([string]$Name)
    foreach ($pat in $DataDenylist) {
        if ($Name -like $pat) { return $true }
    }
    return $false
}

function Test-SameDir {
    # True when two paths name the same directory. Normalizes separators, '.'/'..'
    # and a trailing slash, and compares case-insensitively (Windows paths). An
    # empty side (e.g. $PSScriptRoot on the piped irm|iex lane) is never a match.
    # Does NOT resolve 8.3 short names -- an accepted residual gap: the install dir
    # and the running wrapper share one long path in practice (#157).
    param([string]$A, [string]$B)
    if ((-not $A) -or (-not $B)) { return $false }
    try {
        $na = [System.IO.Path]::GetFullPath($A).TrimEnd('\')
        $nb = [System.IO.Path]::GetFullPath($B).TrimEnd('\')
    } catch { return $false }
    return [string]::Equals($na, $nb, [System.StringComparison]::OrdinalIgnoreCase)
}

function Copy-TreeWithDenylist {
    param([string]$Source, [string]$Destination, [string[]]$ExcludeName = @())
    # Copy each top-level entry (files and whole subtrees) into the install dir,
    # skipping any name on the data denylist. First-segment matching is enough:
    # the denylist protects whole top-level files/folders (history/, .env, ...).
    # -ErrorAction Stop turns a mid-copy failure into a terminating error so the
    # caller's try/catch can stop cleanly instead of running on to 'uv sync' over a
    # half-copied tree ($ErrorActionPreference is 'Continue' at the top level).
    Get-ChildItem -LiteralPath $Source -Force | ForEach-Object {
        if (Test-DenylistMatch -Name $_.Name) { return }
        if ($ExcludeName -contains $_.Name) { return }   # e.g. the running setup.bat (#157)
        Copy-Item -LiteralPath $_.FullName -Destination $Destination -Recurse -Force -ErrorAction Stop
    }
}

function New-ThoughtborneShortcuts {
    param([string]$InstallDir, [switch]$DryRun)
    $startMenu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    $cmdExe = Join-Path $env:SystemRoot 'System32\cmd.exe'
    $icon = Join-Path $InstallDir 'assets\logo\thoughtborne.ico'
    # An installed tree without the pixel icon (D-016) is reachable: a NEWER
    # standalone setup.ps1 installing an OLDER payload (THOUGHTBORNE_VERSION
    # pinned to a pre-D-016 release, or a release download running where a dev
    # ZIP was intended -- the 2026-09-15 incident, #321). A shortcut pointed at
    # a missing .ico renders as the blank-paper default, so fall back to the
    # legacy icon that IS on disk; when neither exists the canonical name stays
    # (no worse than pointing at it unguarded).
    if (-not (Test-Path -LiteralPath $icon)) {
        $legacy = Join-Path $InstallDir 'assets\logo\favicon.ico'
        if (Test-Path -LiteralPath $legacy) { $icon = $legacy }
    }

    # One Start-menu entry (#223, D-014: the standalone settings lane is retired, so
    # there is no separate settings shortcut). Target cmd.exe with  /c "<bat>"  rather
    # than the bat directly: only this form makes the context menu offer "Run as
    # administrator" while a plain left-click and any assigned hotkey keep working
    # (spike #140). The two-quote  /c "<path>"  rule tolerates a space in the profile
    # path (%LOCALAPPDATA% embeds the username, e.g. C:\Users\Tim Wessels\...).
    $shortcuts = @(
        @{ Name = 'Thoughtborne'; Bat = 'Thoughtborne.bat'; Desc = 'Start Thoughtborne voice-to-text' }
    )

    # Remove the legacy standalone-settings shortcut from older installs (#223,
    # D-014): the settings lane is retired, so a lingering entry would point at a
    # now-deleted launcher. Harmless no-op on a fresh install.
    $staleSettings = Join-Path $startMenu 'Thoughtborne Settings.lnk'
    if ($DryRun) {
        Write-Host ("[dry-run] would remove any legacy settings shortcut: {0}" -f $staleSettings)
    } elseif (Test-Path -LiteralPath $staleSettings) {
        Remove-Item -LiteralPath $staleSettings -Force -ErrorAction SilentlyContinue
    }

    if ($DryRun) {
        foreach ($s in $shortcuts) {
            $lnk = Join-Path $startMenu ($s.Name + '.lnk')
            Write-Host ("[dry-run] would write shortcut: {0} -> cmd /c ""{1}\{2}""" -f $lnk, $InstallDir, $s.Bat)
        }
        return
    }

    $shell = New-Object -ComObject WScript.Shell
    foreach ($s in $shortcuts) {
        $lnk = Join-Path $startMenu ($s.Name + '.lnk')
        $batPath = Join-Path $InstallDir $s.Bat
        $argLine = '/c "' + $batPath + '"'
        # Rewrite only when target or arguments actually differ: preserve a user's
        # own tweaks (a hotkey, a changed icon, a RunAs flag), and avoid the
        # Explorer quirk (#140) where rewriting a .lnk can drop a live hotkey.
        if (Test-Path -LiteralPath $lnk) {
            $existing = $shell.CreateShortcut($lnk)
            if (($existing.TargetPath -eq $cmdExe) -and ($existing.Arguments -eq $argLine)) {
                # One exception (D-016): a shortcut from before the pixel icon still
                # points at the retired assets\logo\favicon.ico. Move exactly that,
                # in place, keeping every other property; any other icon is the
                # user's own choice and stays. This one-time save pays the #140
                # price once, only on such installs. Only when the pixel icon is
                # actually on disk (#321): with an older payload $icon resolved to
                # the legacy file above, and retargeting favicon to favicon -- or
                # worse, to a missing file -- repairs nothing.
                if (($existing.IconLocation -like '*\assets\logo\favicon.ico*') -and
                        ($icon -like '*\thoughtborne.ico') -and (Test-Path -LiteralPath $icon)) {
                    $existing.IconLocation = $icon + ',0'
                    $existing.Save()
                }
                continue
            }
        }
        $sc = $shell.CreateShortcut($lnk)
        $sc.TargetPath = $cmdExe
        $sc.Arguments = $argLine
        $sc.WorkingDirectory = $InstallDir
        $sc.IconLocation = $icon + ',0'
        $sc.Description = $s.Desc
        $sc.WindowStyle = 1
        $sc.Save()
        # WScript.Shell silently swallows an invalid path -- verify the file landed.
        # The throw reaches step 7's catch, so the closing lines name it (#264).
        if (-not (Test-Path -LiteralPath $lnk)) { throw "no file appeared at $lnk" }
    }
}

function Get-InstalledVersion {
    param([string]$InstallDir)
    # DisplayVersion for the Apps list, read from the INSTALLED pyproject.toml so
    # the entry reflects whatever is on disk (never the git tag, never a literal).
    # Unparseable -> $null -> the caller omits DisplayVersion rather than faking one.
    $pp = Join-Path $InstallDir 'pyproject.toml'
    if (-not (Test-Path -LiteralPath $pp)) { return $null }
    $text = Get-Content -LiteralPath $pp -Raw -ErrorAction SilentlyContinue
    if (-not $text) { return $null }
    # First line-anchored  version = "..."  . [project] is the first table and its
    # version is the first such line; requires-python is a different key and the
    # URLs carry no bare  version = , so first-match is safe.
    $m = [regex]::Match($text, '(?m)^\s*version\s*=\s*"([^"]+)"')
    if ($m.Success) { return $m.Groups[1].Value }
    return $null
}

function Get-InstallSizeKiB {
    param([string]$InstallDir)
    # EstimatedSize (KiB) for the Apps list, summed over the shipped files but
    # excluding the user-data dirs so a heavy recording pile does not inflate the
    # shown app size. Cosmetic -- any failure returns $null and the caller omits it.
    $skip = @('history', 'voice_archive', 'text_archive')
    try {
        $bytes = (Get-ChildItem -LiteralPath $InstallDir -Force -ErrorAction SilentlyContinue |
                  Where-Object { $_.Name -notin $skip } |
                  Get-ChildItem -Recurse -File -Force -ErrorAction SilentlyContinue |
                  Measure-Object -Property Length -Sum).Sum
        if (-not $bytes) { return $null }
        return [uint32][math]::Ceiling($bytes / 1024)
    } catch { return $null }
}

function Write-UninstallRegistryEntry {
    param([string]$InstallDir, [switch]$DryRun)
    # Per-user Apps-list (Add/Remove Programs) registration -- no admin, HKCU only,
    # so the fully-UAC-free #76 story holds. This writes install metadata with
    # registry cmdlets only: setup.ps1 still collects no secrets and writes no
    # config file (respects D-002 -- the settings app is the only config writer).
    # The uninstall command runs uninstall.ps1 from the install dir; the quiet lane
    # (QuietUninstallString, winget/MDM/automation) carries -Silent and NEVER a
    # delete-data flag, so an automated lane can never remove user data (D-011).
    # Runs on a fresh install AND an in-place update, so DisplayVersion and
    # EstimatedSize refresh every time.
    $regPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Thoughtborne'
    $uninst  = Join-Path $InstallDir 'uninstall.ps1'
    $icon    = Join-Path $InstallDir 'assets\logo\thoughtborne.ico'
    # Same fallback as New-ThoughtborneShortcuts (#321, see the comment there):
    # never register a DisplayIcon path that names no file on this install.
    if (-not (Test-Path -LiteralPath $icon)) {
        $legacy = Join-Path $InstallDir 'assets\logo\favicon.ico'
        if (Test-Path -LiteralPath $legacy) { $icon = $legacy }
    }
    $common  = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File'
    $uStr    = 'powershell.exe {0} "{1}"' -f $common, $uninst
    $qStr    = '{0} -Silent' -f $uStr
    $ver     = Get-InstalledVersion -InstallDir $InstallDir
    $sizeKiB = Get-InstallSizeKiB -InstallDir $InstallDir

    if ($DryRun) {
        $shown = if ($ver) { $ver } else { 'unknown' }
        Write-Host ("[dry-run] would register uninstall entry at {0} (version {1}, uninstall via uninstall.ps1)" -f $regPath, $shown)
        return
    }

    # -ErrorAction Stop on every registry write (#244): provider errors are
    # non-terminating by default (they write a red record and carry on), so without
    # it the caller's catch would never fire and a failed registration would end in
    # a clean "Setup done."
    New-Item -Path $regPath -Force -ErrorAction Stop | Out-Null
    # Use 'DisplayName' here, never a bare 'Name' key (that would trip the shortcut count).
    $values = @{
        DisplayName          = 'Thoughtborne'
        Publisher            = 'Tim Wessels'
        InstallLocation      = $InstallDir
        DisplayIcon          = ('{0},0' -f $icon)
        UninstallString      = $uStr
        QuietUninstallString = $qStr
        HelpLink             = 'https://thoughtborne.app'
        URLInfoAbout         = 'https://thoughtborne.app'
        InstallDate          = (Get-Date -Format 'yyyyMMdd')
    }
    if ($ver) { $values['DisplayVersion'] = $ver }
    foreach ($k in $values.Keys) {
        New-ItemProperty -Path $regPath -Name $k -Value $values[$k] -PropertyType String -Force -ErrorAction Stop | Out-Null
    }
    New-ItemProperty -Path $regPath -Name 'NoModify' -Value 1 -PropertyType DWord -Force -ErrorAction Stop | Out-Null
    New-ItemProperty -Path $regPath -Name 'NoRepair' -Value 1 -PropertyType DWord -Force -ErrorAction Stop | Out-Null
    if ($sizeKiB) {
        New-ItemProperty -Path $regPath -Name 'EstimatedSize' -Value $sizeKiB -PropertyType DWord -Force -ErrorAction Stop | Out-Null
    }
}

function Resolve-InstallDir {
    # Which folder this run installs into (#176): THOUGHTBORNE_INSTALL_DIR, else the
    # one the last setup registered under Installed apps, else the default. Never the
    # folder this script lies in: an unpacked ZIP looks like an installation (D-007).
    # The trims: cmd's  set NAME=D:\TB && ...  puts the space into the value.
    $wanted = "$env:THOUGHTBORNE_INSTALL_DIR".Trim()
    # Made absolute, because the next setup and Thoughtborne.bat read it back from the
    # registry and run from other folders.
    if ($wanted) { return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($wanted) }
    $default = Join-Path $env:LOCALAPPDATA 'Programs\Thoughtborne'
    # -Name yields nothing when the key OR the value is missing, so reading the
    # property below is safe in a session under Set-StrictMode, too.
    $entry = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Thoughtborne' `
                              -Name InstallLocation -ErrorAction SilentlyContinue
    if (-not $entry) { return $default }
    try {
        $known = $entry.InstallLocation.Trim()
        $root = [System.IO.Path]::GetPathRoot($known)
    } catch { return $default }
    # No root: up to 1.3.0 a relative path was registered as typed.
    if (-not $root) { return $default }
    if (Test-Path -LiteralPath "$known\thoughtborne.py") { return $known }
    # The drive is there, the installation is not: moved or deleted, so start afresh.
    if (Test-Path -LiteralPath $root) { return $default }
    # An unplugged drive or an offline share: going on would create a second, empty
    # installation and register that one instead.
    throw (@(
        "Thoughtborne is installed in '$known', but that drive or network share cannot be reached."
        '       Connect it and run setup again. Nothing was changed.'
        '       To install into the default folder instead, open PowerShell and run these two lines.'
        '       If only the drive letter has changed, put the new path of your folder into the first one:'
        '         $env:THOUGHTBORNE_INSTALL_DIR = "$env:LOCALAPPDATA\Programs\Thoughtborne"'
        '         irm https://github.com/timwessels/thoughtborne-windows/releases/latest/download/setup.ps1 | iex'
        '       Your keys, settings and recordings stay in the old folder.'
    ) -join [Environment]::NewLine)
}

function Test-ToolMutex {
    # True while a Thoughtborne process lives anywhere in this Windows session: it
    # holds this mutex (D-004), and Windows drops it with the process, however that
    # ended. A failed look counts as "held": access denied means an elevated instance.
    $mutex = $null
    try {
        $held = [System.Threading.Mutex]::TryOpenExisting('Thoughtborne-SingleInstance', [ref]$mutex)
        # Left open, our own handle would keep the name alive and block the next start.
        if ($held) { $mutex.Dispose() }
        return $held
    } catch { return $true }
}

# --- Main ------------------------------------------------------------------

function Install-Thoughtborne {
    param([switch]$DryRun, [string]$Zip)

    # DryRun via the param (setup.bat -DryRun) OR the env var (the only way a
    # piped irm|iex can request it). DryRun resolves params, detects uv and
    # reports the full plan, but downloads/extracts/copies/syncs/writes nothing.
    $DryRun = $DryRun -or ($env:THOUGHTBORNE_DRYRUN -in @('1', 'true', 'yes'))

    # 1) Resolve parameters (Param/Env -> Default).
    $installDir = Resolve-InstallDir
    $version = if ($env:THOUGHTBORNE_VERSION) { $env:THOUGHTBORNE_VERSION } else { 'latest' }
    # THOUGHTBORNE_ZIP / -Zip (#306, #322): an absolute path to a locally built
    # thoughtborne.zip, staged instead of a release asset -- the maintainer lane
    # that installs an unpublished state (build-release-zip.sh --dev,
    # RELEASING.md). The parameter wins over the env var. Set means set: nothing
    # below falls back to the release download, because a quiet fall-through
    # would turn a test build into a release install.
    $localZip = if ($Zip) { $Zip } else { $env:THOUGHTBORNE_ZIP }

    Write-Host "Thoughtborne setup"
    Write-Host ("  install dir: {0}" -f $installDir)
    if ($localZip) {
        # The release tag plays no part on this lane, so printing it would state
        # something untrue about the install; the ZIP carries its own version.
        Write-Host ("  local zip:   {0}" -f $localZip)
        if ($env:THOUGHTBORNE_VERSION) {
            Write-Host ("  note:        THOUGHTBORNE_VERSION ({0}) is ignored on this lane" -f $env:THOUGHTBORNE_VERSION)
        }
    } else {
        Write-Host ("  version:     {0}" -f $version)
    }
    if ($DryRun) { Write-Host "  mode:        dry-run (no changes will be made)" }
    Write-Host ""

    # Validated up here because step 4's uv bootstrap is the first thing this run
    # writes anywhere (into the user profile), and a mistyped path must cost none of
    # it. Steps 2 and 3 write nothing either, so the only requirement on this block
    # is that it sits ahead of step 4.
    if ($localZip) {
        # First, because a character no path may hold makes every [System.IO.Path]
        # call below THROW rather than answer, and the run would end on the outer
        # catch's raw framework text ("Illegales Zeichen im Pfad." -- localized, and
        # naming a method nobody typed) instead of on a message about the variable
        # that was set. Quotes are how such a character gets in:  cmd's
        # set THOUGHTBORNE_ZIP="C:\..."  keeps them IN the value. The quote is named
        # beside the framework's own list because PowerShell 7 returns a nearly empty
        # one, while a quote is no part of a Windows path either way. Nothing is
        # trimmed off here: this lane installs the file that was named, or none.
        if (($localZip.IndexOfAny([System.IO.Path]::GetInvalidPathChars()) -ge 0) -or $localZip.Contains('"')) {
            Write-Host ("ERROR: THOUGHTBORNE_ZIP / -Zip contains a character no path can hold: '{0}'" -f $localZip)
            Write-Host '       Quotes are the usual cause: cmd keeps them in the value, so set it'
            Write-Host '       without them (set THOUGHTBORNE_ZIP=C:\path\to\thoughtborne.zip).'
            $Global:LASTEXITCODE = 1
            return
        }
        if (-not [System.IO.Path]::IsPathRooted($localZip)) {
            Write-Host ("ERROR: THOUGHTBORNE_ZIP / -Zip must be an absolute path: '{0}'" -f $localZip)
            $Global:LASTEXITCODE = 1
            return
        }
        # -PathType Leaf: a plain Test-Path is true for a directory too, which would
        # then fail deep inside Expand-Archive instead of here.
        if (-not (Test-Path -LiteralPath $localZip -PathType Leaf)) {
            Write-Host ("ERROR: THOUGHTBORNE_ZIP / -Zip does not name a file: '{0}'" -f $localZip)
            Write-Host "       Clear it to install from the published release instead."
            $Global:LASTEXITCODE = 1
            return
        }
        # Expand-Archive (Windows PowerShell 5.1) reads '.zip' and refuses every other
        # extension by name, so a differently named copy of a perfectly good ZIP would
        # fail in the extract -- past the uv bootstrap, which is the late failure this
        # whole block exists to prevent. The comparison is case-insensitive ('.ZIP' is
        # fine); it judges the name, not the contents, which Expand-Archive does too.
        if ([System.IO.Path]::GetExtension($localZip) -ne '.zip') {
            Write-Host ("ERROR: THOUGHTBORNE_ZIP / -Zip must name a .zip file: '{0}'" -f $localZip)
            Write-Host "       Expand-Archive accepts no other extension."
            $Global:LASTEXITCODE = 1
            return
        }
        # Present but unreadable (a lock, an ACL) answers only to an open attempt.
        try {
            [System.IO.File]::OpenRead($localZip).Dispose()
        } catch {
            Write-Host ("ERROR: THOUGHTBORNE_ZIP / -Zip cannot be read: {0}" -f $_.Exception.Message)
            $Global:LASTEXITCODE = 1
            return
        }
    }

    # 2) Fingerprint / refuse guard (before any write). A missing OR empty dir is a
    #    fresh install (an empty dir has nothing to destroy) -- proceed. A non-empty
    #    dir must show a Thoughtborne fingerprint -- a pyproject.toml naming
    #    thoughtborne, or a thoughtborne.py -- otherwise refuse. This closes the path
    #    where a mistyped install dir points at an unrelated folder that has content.
    #    No force flag: the safety default is hard. $installWasFresh (absent or empty
    #    before we touched it) also lets an aborted first copy clean up after itself
    #    in step 5, instead of leaving a partial folder that bricks every re-run.
    #    Exception (the DEFAULT reinstall path): a keep-data uninstall removes the
    #    fingerprint files but leaves user data behind, so a reinstall dir can hold
    #    ONLY denylist residue (.env, history/, ...) and no fingerprint. A dir whose
    #    EVERY entry matches the data denylist -- names only Thoughtborne creates --
    #    is that re-installable residue, not a foreign folder, so proceed: the copy
    #    restores the app and the denylist preserves the residue. One non-denylist
    #    entry and we refuse as before. $installWasFresh stays $false, so the step-5
    #    abort cleanup never wipes the residue.
    $installWasFresh = $true
    if (Test-Path -LiteralPath $installDir) {
        $existing = @(Get-ChildItem -LiteralPath $installDir -Force -ErrorAction SilentlyContinue)
        if ($existing.Count -gt 0) {
            $installWasFresh = $false
            $isThoughtborne = $false
            $pyproject = Join-Path $installDir 'pyproject.toml'
            if (Test-Path -LiteralPath $pyproject) {
                $text = Get-Content -LiteralPath $pyproject -Raw -ErrorAction SilentlyContinue
                if ($text -match 'name\s*=\s*["'']thoughtborne["'']') { $isThoughtborne = $true }
            }
            if (Test-Path -LiteralPath (Join-Path $installDir 'thoughtborne.py')) { $isThoughtborne = $true }
            # Denylist residue: a fingerprint-less dir is still re-installable when
            # every entry is protected user data (reuses the copy-time predicate).
            $isDataResidue = $true
            foreach ($entry in $existing) {
                if (-not (Test-DenylistMatch -Name $entry.Name)) { $isDataResidue = $false; break }
            }
            if ((-not $isThoughtborne) -and (-not $isDataResidue)) {
                Write-Host ("ERROR: refusing to install into '{0}'." -f $installDir)
                Write-Host "       It exists, is not empty, and is not a Thoughtborne folder (no"
                Write-Host "       pyproject.toml naming thoughtborne, and no thoughtborne.py). Pick"
                Write-Host "       an empty or existing-Thoughtborne directory, or set"
                Write-Host "       THOUGHTBORNE_INSTALL_DIR to a different path."
                $Global:LASTEXITCODE = 1
                return
            }
        }
    }

    # 3) Running-instance guard (only meaningful over an existing install; a fresh
    #    install has no log, so this passes silently). Refuse only when all three
    #    hold: this folder's log is fresh, its tail has no 'Program ended', and the
    #    tool's mutex exists. The log alone refuses for minutes after the console
    #    window was closed with the X (no 'Program ended'); the mutex alone refuses
    #    for a tool running from another folder. The process-list check is
    #    deliberately NOT used -- it is unreliable under elevation.
    $logFile = Join-Path $installDir 'thoughtborne.log'
    if (Test-Path -LiteralPath $logFile) {
        $log = Get-Item -LiteralPath $logFile
        $ageMinutes = ((Get-Date) - $log.LastWriteTime).TotalMinutes
        $tail = Get-Content -LiteralPath $logFile -Tail 5 -ErrorAction SilentlyContinue
        $endedCleanly = (($tail -join "`n") -match 'Program ended')
        if (($ageMinutes -lt 3) -and (-not $endedCleanly) -and (Test-ToolMutex)) {
            Write-Host "ERROR: Thoughtborne is running."
            Write-Host "       Close it first with Ctrl+Alt+4, then run setup again."
            $Global:LASTEXITCODE = 1
            return
        }
    }

    # 4) Detect uv on PATH and at the Astral per-user location (a just-installed
    #    uv is not on this session's PATH yet); install via Astral if missing.
    $uv = $null
    $uvCmd = Get-Command uv -ErrorAction SilentlyContinue
    if ($uvCmd) { $uv = $uvCmd.Source }
    $uvUserPath = Join-Path $env:USERPROFILE '.local\bin\uv.exe'
    if ((-not $uv) -and (Test-Path -LiteralPath $uvUserPath)) { $uv = $uvUserPath }

    if (-not $uv) {
        if ($DryRun) {
            Write-Host "[dry-run] would install uv via the Astral installer (astral.sh/uv/install.ps1)"
        } else {
            Write-Host "Installing uv (Astral's Python project manager) ..."
            try {
                Invoke-RestMethod -Uri 'https://astral.sh/uv/install.ps1' | Invoke-Expression
            } catch {
                Write-Host ("ERROR: uv install failed: {0}" -f $_.Exception.Message)
                $Global:LASTEXITCODE = 1
                return
            }
            # Resolve uv for the rest of this run (PATH is not refreshed in-process).
            # Default location first, then uv's receipt in case UV_INSTALL_DIR/XDG_*
            # moved it. We never set UV_INSTALL_DIR ourselves (would fragment the
            # shared user-scoped uv the launcher relies on).
            if (Test-Path -LiteralPath $uvUserPath) {
                $uv = $uvUserPath
            } else {
                $receipt = Join-Path $env:LOCALAPPDATA 'uv\uv-receipt.json'
                if (Test-Path -LiteralPath $receipt) {
                    try {
                        $prefix = (Get-Content -LiteralPath $receipt -Raw | ConvertFrom-Json).install_prefix
                        if ($prefix) {
                            $cand = Join-Path $prefix 'uv.exe'
                            if (Test-Path -LiteralPath $cand) { $uv = $cand }
                        }
                    } catch { }
                }
            }
            if (-not $uv) {
                Write-Host "ERROR: uv was installed but could not be located afterwards."
                $Global:LASTEXITCODE = 1
                return
            }
        }
    } else {
        Write-Host ("uv found: {0}" -f $uv)
    }

    # 5) Fetch the code snapshot (temp-staged so an aborted/corrupt download never
    #    touches the live install) and copy it in under the data denylist. Asset
    #    names (setup.ps1 / thoughtborne.zip) are fixed by the release ritual
    #    (RELEASING.md, D-006). With THOUGHTBORNE_ZIP set, no release URL is formed
    #    at all (#306) -- the local file is a source beside the release, never a
    #    rewrite of it.
    if (-not $localZip) {
        if ($version -eq 'latest') {
            $zipUrl = 'https://github.com/timwessels/thoughtborne-windows/releases/latest/download/thoughtborne.zip'
        } else {
            $zipUrl = "https://github.com/timwessels/thoughtborne-windows/releases/download/$version/thoughtborne.zip"
        }
    }

    # In-place update self-overwrite guard (#157, D-007). On the update lane the
    # running setup.bat is $PSScriptRoot\setup.bat (setup.bat launches us via
    # %~dp0setup.ps1), and cmd.exe streams that .bat by byte offset while we run --
    # replacing it mid-run misparses its tail the moment its bytes ever differ from
    # the on-disk copy. Skip exactly that one file when the copy target IS the
    # script's own folder. setup.ps1 is preparsed by -File and safe to refresh, so
    # only setup.bat is held back; a wrapper change reaches an existing install on a
    # fresh (re-)install, not an in-place update (an accepted, documented trade).
    $excludeCopy = @()
    if (Test-SameDir $PSScriptRoot $installDir) { $excludeCopy = @('setup.bat') }

    if ($DryRun) {
        if ($localZip) {
            Write-Host ("[dry-run] would install from local ZIP: {0}" -f $localZip)
        } else {
            Write-Host ("[dry-run] would download: {0}" -f $zipUrl)
        }
        Write-Host ("[dry-run] would extract, strip any single wrapper folder, and copy into: {0}" -f $installDir)
        if ($excludeCopy.Count -gt 0) {
            Write-Host "[dry-run] in-place update: would keep the running setup.bat (not self-overwritten, #157)"
        }
        Write-Host ("[dry-run] user-data denylist (never copied/deleted): {0}" -f ($DataDenylist -join ', '))
    } else {
        $tempDir = Join-Path $env:TEMP ('thoughtborne-setup-' + [guid]::NewGuid().ToString())
        New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
        if ($localZip) {
            # Read straight from the maintainer's file -- Expand-Archive only reads
            # it, so there is nothing to stage into the temp dir but the extract.
            $zipPath = $localZip
            Write-Host ("Installing from local ZIP: {0}" -f $zipPath)
        } else {
            $zipPath = Join-Path $tempDir 'thoughtborne.zip'
            Write-Host "Downloading Thoughtborne ..."
            try {
                (New-Object System.Net.WebClient).DownloadFile($zipUrl, $zipPath)
            } catch {
                Write-Host ("ERROR: download failed: {0}" -f $_.Exception.Message)
                Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
                $Global:LASTEXITCODE = 1
                return
            }
        }
        $extractDir = Join-Path $tempDir 'extracted'
        try {
            Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force
        } catch {
            Write-Host ("ERROR: extract failed: {0}" -f $_.Exception.Message)
            Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
            $Global:LASTEXITCODE = 1
            return
        }
        # Strip-if-present: a ZIP with exactly one top-level dir and no top-level
        # files is a wrapper layout -- descend into it. Otherwise the extract root
        # is the tree root. (The release ritual ships a flat tree, RELEASING.md;
        # the strip stays as defensive tolerance for a wrapper layout.)
        $rootItems = @(Get-ChildItem -LiteralPath $extractDir -Force)
        $topFiles = @($rootItems | Where-Object { -not $_.PSIsContainer })
        $topDirs = @($rootItems | Where-Object { $_.PSIsContainer })
        if (($topFiles.Count -eq 0) -and ($topDirs.Count -eq 1)) {
            $treeRoot = $topDirs[0].FullName
        } else {
            $treeRoot = $extractDir
        }
        New-Item -ItemType Directory -Path $installDir -Force | Out-Null
        Write-Host "Installing files ..."
        try {
            Copy-TreeWithDenylist -Source $treeRoot -Destination $installDir -ExcludeName $excludeCopy
        } catch {
            Write-Host ("ERROR: copying files into '{0}' failed: {1}" -f $installDir, $_.Exception.Message)
            Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
            # A fresh install that aborted mid-copy would otherwise leave a partial,
            # non-fingerprinted folder that every re-run then refuses (a brick). It
            # holds no user data -- a fresh dir had none, and the denylist never
            # copies any -- so clearing it is safe and lets a re-run start clean. An
            # existing Thoughtborne install (not fresh) keeps its fingerprint and is
            # left untouched.
            if ($installWasFresh) {
                Remove-Item -LiteralPath $installDir -Recurse -Force -ErrorAction SilentlyContinue
            }
            $Global:LASTEXITCODE = 1
            return
        }
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }

    # 6) uv sync (rebuilds .venv from pyproject.toml + uv.lock). Capture the native
    #    exit code explicitly -- native failures do not trip $ErrorActionPreference.
    if ($DryRun) {
        Write-Host ("[dry-run] would run 'uv sync' in {0}" -f $installDir)
    } else {
        Write-Host "Setting up the Python environment (uv sync) ..."
        Write-Host "(the first run may download a ~22 MB Python -- seconds to a couple of minutes)"
        Push-Location -LiteralPath $installDir
        try {
            & $uv sync
            $syncExit = $LASTEXITCODE
        } finally {
            Pop-Location   # never leak the pushed cwd on the irm|iex lane
        }
        if ($syncExit -ne 0) {
            Write-Host ("ERROR: 'uv sync' failed (exit code {0})." -f $syncExit)
            $Global:LASTEXITCODE = 1
            return
        }
    }

    # 7) Start-menu shortcuts. Wrapped (#244): a COM failure here -- a blocked script
    #    host, a redirected or offline Start-menu folder -- must not abort an otherwise
    #    complete install, so warn and carry on. Kept separate from the 7b wrapper: a
    #    failed shortcut must not skip the Apps-list registration.
    $shortcutFailed = $false
    try {
        New-ThoughtborneShortcuts -InstallDir $installDir -DryRun:$DryRun
    } catch {
        $shortcutFailed = $true
        Write-Host ("WARNING: Start-menu shortcut could not be created: {0}" -f $_.Exception.Message)
    }

    # 7b) Per-user Apps-list (Add/Remove Programs) registration, so Thoughtborne
    #     shows under Settings > Installed apps with a working Uninstall. Runs after
    #     the copy (it reads the installed pyproject.toml and points DisplayIcon at
    #     the copied thoughtborne.ico) and on every run (fresh install and in-place
    #     update). Install metadata only, registry cmdlets only -- no secrets, no
    #     config file (D-002); the uninstall is uninstall.ps1, whose quiet lane
    #     never deletes user data (D-011). Wrapped (#244): a failed registration used
    #     to pass unnoticed, leaving no Uninstall entry behind a clean "Setup done."
    $registryFailed = $false
    try {
        Write-UninstallRegistryEntry -InstallDir $installDir -DryRun:$DryRun
    } catch {
        $registryFailed = $true
        Write-Host ("WARNING: could not register Thoughtborne under Installed apps: {0}" -f $_.Exception.Message)
    }

    # 7c) Tell the shell that shortcuts and icons changed (SHChangeNotify with
    #     SHCNE_ASSOCCHANGED) -- the standard post-install nudge, sent by MSI and
    #     the common installer builders alike, so Explorer re-reads icons without
    #     a re-login. Without it a repaired shortcut icon (#321) can sit behind
    #     the stale icon cache indefinitely. Cosmetic and fail-open; the Win11
    #     pinned-Start tile keeps a cache of its own and may still lag until the
    #     tile is re-pinned or its host process restarts.
    if ($DryRun) {
        Write-Host "[dry-run] would notify the shell that shortcut icons changed (SHChangeNotify)"
    } else {
        try {
            if (-not ('ThoughtborneSetup.Shell' -as [type])) {
                $sig = '[DllImport("shell32.dll")] public static extern void ' +
                       'SHChangeNotify(int wEventId, int uFlags, IntPtr dwItem1, IntPtr dwItem2);'
                Add-Type -Namespace ThoughtborneSetup -Name Shell -MemberDefinition $sig -ErrorAction Stop
            }
            # 0x08000000 = SHCNE_ASSOCCHANGED, 0x0 = SHCNF_IDLIST (async -- never
            # blocks the install waiting on the shell).
            [ThoughtborneSetup.Shell]::SHChangeNotify(0x08000000, 0x0, [IntPtr]::Zero, [IntPtr]::Zero)
        } catch { }
    }

    # 8) Hand off by starting the tool itself (#223, D-014): the standalone settings
    #    lane is gone. A keyless install opens as the #200 shop window and auto-launches
    #    the first-run wizard -- the intended first-run experience -- so starting the
    #    tool IS the onboarding hand-off. setup.ps1 still collects no secrets (D-002).
    #    The running-instance guard (step 3) already turned setup away if a tool was
    #    running FROM THIS install dir, so this start does not collide with it. A tool
    #    running from a DIFFERENT checkout (the git-clone lane) is invisible to that
    #    log-based guard and still owns the global hotkeys + the D-004 mutex, so this
    #    start would hit the #166 second-instance refusal (0 hotkeys): the new instance
    #    flashes a short-lived console with the ALREADY-RUNNING notice, then exits on
    #    its own -- no lasting window; that is an accepted edge of the convenience
    #    hand-off.
    $toolBat = Join-Path $installDir 'Thoughtborne.bat'
    if ($DryRun) {
        Write-Host ("[dry-run] would start Thoughtborne (opens the setup wizard on a keyless install): {0}" -f $toolBat)
        Write-Host ""
        Write-Host "[dry-run] plan complete -- nothing was changed."
        $Global:LASTEXITCODE = 0   # explicit success signal (never a stale session value)
        return
    }

    Write-Host ""
    # The closing line names what did not happen (#244) instead of a flat success.
    # "may not appear": an in-place update can leave an older or half-written entry
    # behind, so "is not listed" would not be true in every failure state.
    if ($shortcutFailed -or $registryFailed) {
        Write-Host "Setup done, with warnings:"
        if ($shortcutFailed) {
            Write-Host "  - no Start-menu shortcut was created; start the tool via Thoughtborne.bat in the install folder."
        }
        if ($registryFailed) {
            Write-Host "  - Thoughtborne may not appear under Settings > Installed apps; to uninstall later, run uninstall.ps1 from the install folder."
        }
    } else {
        Write-Host "Setup done."
    }
    if (Test-Path -LiteralPath $toolBat) {
        Write-Host "Starting Thoughtborne (on a keyless install it opens the setup wizard so you can pick a provider and paste your API key)."
        try {
            Start-Process -FilePath $toolBat -WorkingDirectory $installDir | Out-Null
        } catch {
            Write-Host "(Could not auto-start it -- launch 'Thoughtborne' from the Start menu.)"
        }
    } else {
        Write-Host "Open 'Thoughtborne' from the Start menu to begin -- it opens the setup wizard on a keyless install."
    }
    $Global:LASTEXITCODE = 0   # explicit success signal (never a stale session value)
}

Optimize-SecurityProtocol
try {
    Install-Thoughtborne -DryRun:$DryRun -Zip:$Zip
} catch {
    Write-Host ("ERROR: {0}" -f $_.Exception.Message)
    $Global:LASTEXITCODE = 1
}

# The one gated exit (iex-safe). setup.bat runs this via  -File  and sets
# THOUGHTBORNE_FROM_BAT so it gets a real process exit code (a -File run reports 0
# unless the script actually calls exit) -- letting the wrapper show the error and
# pause. The piped  irm | iex  lane never sets this env var, so it falls straight
# through, leaving only $LASTEXITCODE set and the user's session open.
if ($env:THOUGHTBORNE_FROM_BAT -eq '1') { exit $Global:LASTEXITCODE }
