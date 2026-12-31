#!/usr/bin/env python3
"""Structural guard for the #76 install mechanics (setup.ps1 / setup.bat).

Runs on plain Python -- no Windows, no PowerShell -- so it is a deliberately
STATIC check: it reads the shipped installer scripts as text/bytes and asserts
their structure and hard invariants. It does NOT execute PowerShell (pwsh is not
available on the Linux dev box), so real behavior -- the execution-policy bypass
on a Restricted client, the uv bootstrap and `uv sync`, the ZIP fetch/extract/
strip (from a release URL or, since #306, from a local THOUGHTBORNE_ZIP), the
actual DryRun *output*, shortcut creation and the "Run as administrator" verb,
the guard actually refusing -- is out of reach here and belongs to the
hands-on / Windows-Sandbox `test` issue (see sandbox/). This guard is a drift
alarm for the invariants, not a correctness proof.

    python3 test_setup.py           # verify, exit non-zero on failure
    python3 test_setup.py --show    # also print the parsed denylist + shortcuts

Sibling of test_console_ui.py / test_hotkey_overrides.py: a CASES list, PASS/
FAIL print, non-zero exit on failure.
"""
import re
import sys
import xml.etree.ElementTree as ET
from fnmatch import fnmatch
from pathlib import Path

from restart_signal import TOOL_MUTEX_NAME

REPO = Path(__file__).resolve().parent
SHOW = "--show" in sys.argv


def read_bytes(name):
    return (REPO / name).read_bytes()


def read_text(name):
    # setup.ps1 / setup.bat are ASCII by invariant; decode strictly so a stray
    # non-ASCII byte surfaces here too, not just in the byte-level case.
    return (REPO / name).read_text(encoding="ascii")


_BOMS = (b"\xef\xbb\xbf", b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff",
         b"\xff\xfe", b"\xfe\xff")

# #181: the sandbox install-verification harness files.
WSB = "sandbox/thoughtborne-install-test.wsb"
VERIFY = "sandbox/verify-in-sandbox.ps1"
LAUNCHER = "sandbox/run-sandbox.ps1"
WSB_HOST_PLACEHOLDER = "SANDBOX_HOSTFOLDER_ABS_PATH"
# #191: the settings-window lane's host-side grading contract.
CHECKLIST = "sandbox/settings-shot-checklist.md"
SANDBOX_DOCS = ("sandbox/README.md", CHECKLIST)


def read_source(name):
    # The TOOL's own sources (thoughtborne.py, hotkey_manager.py, ...) carry
    # non-ASCII by design -- read them utf-8, never through the ASCII read_text
    # the installer/harness scripts are held to.
    return (REPO / name).read_text(encoding="utf-8")


def ps_code_lines(name):
    # A PowerShell script's lines with whole-line comments dropped, so a comment
    # that merely NAMES a construct can never satisfy a structural check (the idiom
    # test_sandbox_launcher_present_and_safe uses inline).
    return [ln for ln in read_text(name).splitlines() if not ln.strip().startswith("#")]

# #209: the GUI uninstaller.
UNINSTALL = "uninstall.ps1"


# ======================================================================
# Hard invariants
# ======================================================================

def test_ascii_only_no_bom():
    # Thoughtborne.bat joins the installer scripts here because the #188 ZIP-lane
    # guard adds new echo/comment text to it, and the cmd default codepage garbles
    # non-ASCII (see the file's own header comment).
    for name in ("setup.ps1", "setup.bat", "Thoughtborne.bat"):
        data = read_bytes(name)
        for bom in _BOMS:
            assert not data.startswith(bom), f"{name}: starts with a BOM ({bom!r})"
        bad = [i for i, b in enumerate(data) if b >= 0x80]
        assert not bad, f"{name}: non-ASCII byte(s) at offset(s) {bad[:5]}"


def test_no_ungated_exit():
    # iex-safety: an `exit` reached via  irm | iex  closes the user's whole
    # PowerShell session, so setup.ps1 must unwind with `return` on every path the
    # pipe lane can reach. The ONE permitted exit is the process-exit-code signal
    # for the setup.bat (-File) lane, gated behind THOUGHTBORNE_FROM_BAT -- an env
    # var only setup.bat sets, never the pipe. So: no line-starting `exit`, and any
    # `exit $...` / `{ exit` embedded mid-line must carry that gate on the same line.
    saw_gated = False
    for i, line in enumerate(read_text("setup.ps1").splitlines(), 1):
        s = line.strip()
        is_exit_stmt = (s.lower().startswith("exit")
                        or re.search(r"\bexit\b\s+\$", s) is not None
                        or re.search(r"\{\s*exit\b", s) is not None)
        if not is_exit_stmt:
            continue
        assert "THOUGHTBORNE_FROM_BAT" in s, \
            f"setup.ps1:{i}: ungated exit -- would close the iex session: {s!r}"
        saw_gated = True
    assert saw_gated, "expected the THOUGHTBORNE_FROM_BAT-gated setup.bat-lane exit, found none"


def test_denylist_covers_user_data():
    text = read_text("setup.ps1")
    m = re.search(r"#\s*DENYLIST-BEGIN(.*?)#\s*DENYLIST-END", text, re.S)
    assert m, "DENYLIST-BEGIN/END sentinels not found in setup.ps1"
    globs = re.findall(r"'([^']+)'", m.group(1))
    assert globs, "no denylist patterns parsed between the sentinels"
    user_data = [".env", ".env.local", ".env.dev.local",
                 "personal_settings.json",
                 "personal_settings.backup-2026-09-19_120000.json",  # D-026 backups
                 "runtime_state.json", "history",
                 "thoughtborne.log", "thoughtborne.log.1", ".venv",
                 "voice_archive", "text_archive"]
    for path in user_data:
        assert any(fnmatch(path, g) for g in globs), \
            f"user-data name {path!r} matched no denylist glob {globs}"
    # ...but the shipped template MUST survive the copy. .env.example is not user
    # data, and a too-broad glob like `.env*` would wrongly eat it (#76 finding 10).
    assert not any(fnmatch(".env.example", g) for g in globs), \
        f".env.example is caught by a denylist glob {globs} -- the template would be dropped"


# ======================================================================
# Structural presence (drift alarms -- behavior lives in the sandbox)
# ======================================================================

def test_fingerprint_refusal_present():
    text = read_text("setup.ps1")
    assert "pyproject.toml" in text, "no pyproject.toml fingerprint reference"
    assert re.search(r"thoughtborne", text), "no thoughtborne name reference"
    assert "thoughtborne.py" in text, "no thoughtborne.py fingerprint reference"
    assert re.search(r"refus", text, re.I), "no refuse path for a non-Thoughtborne dir"


def _check_running_condition(name):
    # #176: refuse only when all three hold. Without the mutex, a tool closed with the
    # window's X counts as running for minutes; without the 'Program ended' check, a
    # tool running from another folder blocks this one. The scripts carry the mutex
    # name as text, so hold it to the one the tool creates.
    code = "\n".join(ps_code_lines(name))
    assert "($ageMinutes -lt 3) -and (-not $endedCleanly) -and (Test-ToolMutex)" in code, \
        f"{name}: the running guard is not 'fresh log, no Program ended, mutex exists'"
    names = re.findall(r"\$held = \[System\.Threading\.Mutex\]::TryOpenExisting\('([^']+)'", code)
    assert names == [TOOL_MUTEX_NAME], f"{name}: probes {names}, the tool holds {TOOL_MUTEX_NAME!r}"
    assert "if ($held) { $mutex.Dispose() }" in code, \
        f"{name}: the probe keeps its handle, which would block the tool's next start"
    assert "return $held\n    } catch { return $true }" in code, \
        f"{name}: the probe does not say 'running' for a held or a denied mutex (elevated tool)"


def test_running_instance_guard_present():
    _check_running_condition("setup.ps1")
    text = read_text("setup.ps1")
    assert "thoughtborne.log" in text, "running-instance guard: no log reference"
    assert "Program ended" in text, "running-instance guard: no 'Program ended' check"
    assert "LastWriteTime" in text, "running-instance guard: no mtime/heartbeat check"


def test_install_dir_resolution():
    # #176: the variable wins, then the folder the last setup registered, then the
    # default -- and never the script's own location (D-007).
    code = "\n".join(ps_code_lines("setup.ps1"))
    assert re.search(r"\$installDir = Resolve-InstallDir$", code, re.M), \
        "setup.ps1 does not take the install dir from Resolve-InstallDir"
    m = re.search(r"^function Resolve-InstallDir \{(.*?)^\}", code, re.S | re.M)
    assert m, "function Resolve-InstallDir not found in setup.ps1"
    body, pos = m.group(1), -1
    for step in ("if ($wanted) { return $ExecutionContext.SessionState.Path.GetUnresolvedProviderPath",
                 "-Name InstallLocation -ErrorAction SilentlyContinue",
                 "if (-not $entry) { return $default }",
                 r'if (Test-Path -LiteralPath "$known\thoughtborne.py") { return $known }',
                 "if (Test-Path -LiteralPath $root) { return $default }", "throw ("):
        assert body.find(step) > pos, f"Resolve-InstallDir: step missing or out of order: {step}"
        pos = body.find(step)
    assert "PSScriptRoot" not in body and "PSCommandPath" not in body, \
        "Resolve-InstallDir derives the folder from the script's location (D-007)"


def test_registered_folder_key_is_shared():
    # setup.ps1 writes the entry and reads it back, Thoughtborne.bat reads it and
    # uninstall.ps1 removes it: one key, spelled out in each place.
    key = r"\Software\Microsoft\Windows\CurrentVersion\Uninstall\Thoughtborne"
    for name, count in (("setup.ps1", 2), (UNINSTALL, 1), ("Thoughtborne.bat", 1)):
        found = len(re.findall(re.escape(key) + r"(?=['\"])", read_text(name)))
        assert found == count, f"{name}: expected the Installed-apps key {count}x, found {found}"
    assert re.search(r"InstallLocation\s+= \$InstallDir", read_text("setup.ps1")), \
        "setup.ps1 no longer registers InstallLocation, which update and launcher read"


def test_dryrun_present():
    text = read_text("setup.ps1")
    assert re.search(r"param\s*\(\s*\[switch\]\s*\$DryRun", text), \
        "no [switch]$DryRun param declared"
    assert "$env:THOUGHTBORNE_DRYRUN" in text, "$env:THOUGHTBORNE_DRYRUN not honored"
    gates = len(re.findall(r"if\s*\(\s*\$DryRun\s*\)", text))
    assert gates >= 4, f"expected several $DryRun-gated side effects, found {gates}"
    # The gated side effects must actually exist to be gated.
    assert "DownloadFile" in text, "no download step to gate"
    assert re.search(r"&\s*\$uv\s+sync", text), "no 'uv sync' step to gate"


def test_local_zip_lane_has_no_download_fallback():
    """#306: with THOUGHTBORNE_ZIP set, setup.ps1 stages that local file instead of
    a release asset. The one failure mode this must not have is a quiet
    fall-through to the download -- it would turn a test build into a release
    install, and you would not notice, because you are looking at the very install
    you built it to look at. Five static statements, all over the comment-free
    code so a comment naming a construct can never satisfy them; that the lane
    WORKS is not among them, and no PowerShell runs here."""
    lines = ps_code_lines("setup.ps1")
    code = "\n".join(lines)
    # The env var by its exact name: THOUGHTBORNE_ZIP_PATH would satisfy a
    # substring test while THOUGHTBORNE_ZIP, the name every reader of this feature
    # sets, silently installed the release. ${env:...} is the same read.
    env_read = re.compile(r"\$\{?env:THOUGHTBORNE_ZIP\}?(?!\w)")
    assert env_read.search(code), "setup.ps1 reads no THOUGHTBORNE_ZIP"
    assert "$zipPath = $localZip" in code, \
        "the local ZIP is validated but never staged -- $zipPath is not set from it"

    # 1) $localZip is assigned exactly ONCE, and that one assignment reads the env
    #    var -- so for the rest of the function its truthiness IS "THOUGHTBORNE_ZIP
    #    was set". That is what turns 2)-4) from descriptions into proofs: a guard
    #    rewritten to warn and null the variable satisfies every one of them and
    #    quietly installs the release, which is the failure mode above. Written by
    #    NAME rather than by the one spelling, because PowerShell has more ways to
    #    empty a variable than the sigil form: a scope prefix, a ${...} form, a
    #    compound operator, localZip as the first target of a list assignment, and
    #    the *-Variable cmdlets (and their sv/clv/rv/nv aliases, and the Variable:
    #    provider), which write it with no sigil in sight -- each of those was
    #    measured to blank the variable in Windows PowerShell 5.1.
    assign = re.compile(
        r"\$(?:\w+:)?\{?localZip\}?(?:[ \t]*,[ \t]*\$[^\s,=]+)*"
        r"[ \t]*(?:[-+*/%]|\?\?)?=(?!=)"
        r"|(?:(?:Set|Clear|Remove|New)-Variable|\b(?:sv|clv|rv|nv)\b|Variable:)"
        r"[^\n]*\blocalZip\b")
    assigns = [ln.strip() for ln in lines if assign.search(ln)]
    assert len(assign.findall(code)) == 1 and len(assigns) == 1, \
        f"$localZip is written {len(assign.findall(code))} times, expected once " \
        f"(its definition): {assigns} -- a second write puts a set " \
        "THOUGHTBORNE_ZIP back on the release download with every other check here " \
        "still green"
    assert env_read.search(assigns[0]), \
        f"$localZip is not assigned from $env:THOUGHTBORNE_ZIP: {assigns[0]!r} -- its " \
        "truthiness no longer means 'the maintainer asked for a local ZIP'"

    # 2) One download call site, so 3) can speak about exclusivity at all.
    dl = re.findall(r"WebClient\)\.DownloadFile\(", code)
    assert len(dl) == 1, \
        f"expected exactly one download call site, found {len(dl)} -- the local-ZIP " \
        "lane can only be proven exclusive against a single one"

    # 3) Every release URL is formed inside the  if (-not $localZip)  gate. With 1)
    #    holding, no later edit can reach a release URL from the local lane. The cut
    #    is the fork's own 4-space closing brace (the inner latest/tag branches
    #    close at 8).
    m = re.search(r"if \(-not \$localZip\) \{(.*?)\n    \}", code, re.S)
    assert m, "the release URL is not gated on  if (-not $localZip)"
    urls_total = len(re.findall(r"\$zipUrl\s*=(?!=)", code))
    urls_gated = len(re.findall(r"\$zipUrl\s*=(?!=)", m.group(1)))
    assert urls_total and urls_total == urls_gated, \
        f"{urls_total - urls_gated} of {urls_total} $zipUrl assignments sit outside " \
        "the  if (-not $localZip)  gate -- a set THOUGHTBORNE_ZIP could still fetch " \
        "the release"

    # 4) Every set-but-unusable branch ENDS the run: LASTEXITCODE and a return, and
    #    no reach for the download. Dropping the return would leave the run walking
    #    on into the fetch with a path it has just called unusable.
    guards = [i for i in range(len(code)) if code.startswith("ERROR: THOUGHTBORNE_ZIP", i)]
    assert guards, "no  ERROR: THOUGHTBORNE_ZIP  branch found -- a bad path is silent"
    for i in guards:
        end = code.index("\n        }", i)
        branch = code[i:end]
        first = branch.splitlines()[0]
        assert "$Global:LASTEXITCODE = 1" in branch, \
            f"a THOUGHTBORNE_ZIP guard does not set LASTEXITCODE: {first!r}"
        assert re.search(r"(?m)^\s*return\s*$", branch), \
            f"a THOUGHTBORNE_ZIP guard does not return -- the run would continue to " \
            f"the release download: {first!r}"
        assert "$zipUrl" not in branch and "DownloadFile" not in branch, \
            f"a THOUGHTBORNE_ZIP guard reaches for the release download: {first!r}"

    # 5) The block sits ahead of the uv bootstrap -- the first thing this run writes
    #    anywhere (into the user profile). "Nothing partially written" is the
    #    promise a bad path is answered with; a mistyped path that costs a uv
    #    install has already broken it.
    uv_bootstrap = code.find("Invoke-RestMethod -Uri 'https://astral.sh/uv/install.ps1'")
    assert uv_bootstrap > 0, "the uv bootstrap is no longer recognizable here"
    assert max(guards) < uv_bootstrap, \
        "a THOUGHTBORNE_ZIP guard sits after the uv bootstrap -- a mistyped path " \
        "would cost a uv install before anything tells the maintainer it is wrong"


def test_shortcuts():
    text = read_text("setup.ps1")
    names = re.findall(r"@\{\s*Name\s*=", text)
    assert len(names) == 1, f"expected exactly one shortcut, found {len(names)}"
    assert "Name = 'Thoughtborne'" in text, "missing 'Thoughtborne' shortcut"
    # The standalone settings shortcut is retired (#223, D-014). Assert the exact
    # shortcut-definition absence, NOT a bare 'Thoughtborne Settings' substring -- the
    # stale-removal line legitimately names 'Thoughtborne Settings.lnk' (.lnk != .bat).
    assert "Name = 'Thoughtborne Settings'" not in text, "the standalone settings shortcut must be gone (#223)"
    assert "'Thoughtborne.bat'" in text, "shortcut does not reference Thoughtborne.bat"
    # The retired standalone launcher must not be referenced anywhere in the installer
    # (shortcut, hand-off, comment). Compose the forbidden name so this guard does not
    # itself trip the repo-wide grep-proof for the literal (#223, D-014).
    retired_launcher = "Thoughtborne-Settings" + ".bat"
    assert retired_launcher not in text, f"setup.ps1 must not reference the retired {retired_launcher} (#223)"
    assert "cmd.exe" in text, "shortcut target is not cmd.exe"
    assert "thoughtborne.ico" in text, "shortcut carries no thoughtborne.ico icon (D-016)"
    assert "'/c \"'" in text, "shortcut does not use the cmd /c \"...\" form (#140)"
    # In-place updates strip a stale standalone-settings shortcut from older installs
    # (#223, D-014); the dry-run plan announces it. Positive assertion on the removal.
    assert "[dry-run] would remove any legacy settings shortcut" in text, \
        "setup.ps1 does not remove the legacy 'Thoughtborne Settings' shortcut on update (#223)"


def test_handoff_starts_tool():
    # The post-install hand-off starts the TOOL (Thoughtborne.bat), not a standalone
    # settings app (#223, D-014): a keyless install opens the tool's #200 shop window,
    # which auto-launches the first-run wizard. Positive assertions on the $toolBat
    # resolution, the dry-run plan line, and the real Start-Process -- the complement to
    # test_shortcuts' negative guard that the retired launcher is referenced nowhere.
    text = read_text("setup.ps1")
    assert re.search(r"\$toolBat\s*=\s*Join-Path\s+\$installDir\s+'Thoughtborne\.bat'", text), \
        "the hand-off does not resolve $toolBat to the tool's Thoughtborne.bat (#223)"
    assert "[dry-run] would start Thoughtborne" in text, \
        "the hand-off has no '[dry-run] would start Thoughtborne' plan line (#223)"
    assert re.search(r"Start-Process\s+-FilePath\s+\$toolBat", text), \
        "the hand-off does not Start-Process the tool ($toolBat) (#223)"


def test_no_secret_collection():
    # respects D-002: the settings app is the only config writer. setup.ps1 must
    # never collect a key or write a config file.
    text = read_text("setup.ps1")
    assert "Read-Host" not in text, "setup.ps1 must not prompt for input (no Read-Host)"
    assert "Set-Content" not in text, "setup.ps1 must not write files (no Set-Content)"
    assert "Out-File" not in text, "setup.ps1 must not write files (no Out-File)"
    for key in ("SONIOX_API_KEY", "GROQ_API_KEY"):
        assert key not in text, f"setup.ps1 must not reference {key}"


def test_launcher_astral_fallback():
    astral = r"%USERPROFILE%\.local\bin\uv.exe"
    for name in ("Thoughtborne.bat",):
        assert astral in read_text(name), \
            f"{name}: no Astral per-user uv fallback ({astral})"


def test_zip_lane_guard():
    # #188: a fail-open guard at the top of Thoughtborne.bat warns when the tool is
    # launched from an unpacked release ZIP (git archive = a clone minus .git) sitting
    # in a download folder next to setup.bat, so its .venv/history/.env do not scatter
    # there. Static drift alarm for the three AND-chained conditions, a pause, and the
    # fail-open structure (the guard jumps nowhere). That installed copies and git
    # clones actually stay silent is behavior for the sandbox / hands-on lane.
    text = read_text("Thoughtborne.bat")
    m = re.search(r'(if /I not "%~dp0".*?\n\))', text, re.S)
    assert m, "no ZIP-lane guard if-block found in Thoughtborne.bat"
    guard = m.group(1)
    # the three detection components, AND-chained on the if line
    assert r'"%LOCALAPPDATA%\Programs\Thoughtborne\"' in guard, \
        r"guard does not compare against the install dir %LOCALAPPDATA%\Programs\Thoughtborne"
    assert r'if not exist "%~dp0.git\"' in guard, \
        "guard does not check for an absent .git directory"
    assert r'if exist "%~dp0setup.bat"' in guard, \
        "guard does not check for setup.bat sitting beside it"
    # #176: an installation in a custom folder is exempt too. The query sits inside
    # the block, so the default folder and a git clone never run it; reg.exe has its
    # full path because cmd searches the current folder first.
    assert r"%SystemRoot%\System32\reg.exe query" in guard and "/v InstallLocation" in guard, \
        "guard does not look up the registered install folder"
    assert r'"%~dp0"=="%%~fD\"' in guard and "if not defined TB_INSTALLED (" in guard, \
        "guard does not exempt the registered install folder"
    assert '"tokens=2,*"' in guard and r'("%%B\.")' in guard, \
        "guard misses a registered folder with a space in it or a backslash at its end"
    # cmd parses the block even when it is skipped: a ")" out of an unquoted variable
    # (a user folder like "Tim (x)") would break every start.
    for ln in guard.splitlines():
        assert not (ln.strip().startswith("echo") and "%" in ln), \
            f"guard echoes a variable inside the block: {ln.strip()}"
    # it pauses so the note is readable, then continues
    assert "pause" in guard, "guard does not pause for the note to be read"
    # fail-open: the guard block must never abort -- no exit, no goto out of it
    assert not re.search(r"\bexit\b", guard, re.I), \
        "guard contains an 'exit' -- it must fail open (one keypress continues)"
    assert "goto" not in guard.lower(), \
        "guard contains a 'goto' -- it must fall through, never jump away"


def test_setup_bat_wrapper():
    text = read_text("setup.bat")
    assert "%~dp0setup.ps1" in text, "setup.bat does not invoke the co-located setup.ps1"
    assert "-ExecutionPolicy Bypass" in text, "setup.bat does not pass -ExecutionPolicy Bypass"
    assert "-File" in text, "setup.bat does not use -File"
    assert "%*" in text, "setup.bat does not forward its args (%*)"


def test_setup_bat_error_handling():
    # The double-click / ZIP lane must let the user READ a failure (the cmd window
    # would otherwise close instantly) and hand a real exit code back: a -File run
    # reports errorlevel 0 unless the script exits, so setup.bat signals setup.ps1
    # via THOUGHTBORNE_FROM_BAT and pauses on a nonzero code (#76 finding 2).
    text = read_text("setup.bat")
    assert "THOUGHTBORNE_FROM_BAT" in text, \
        "setup.bat does not signal the -File lane (THOUGHTBORNE_FROM_BAT) for a real exit code"
    assert "errorlevel" in text.lower(), "setup.bat does not branch on the exit code (errorlevel)"
    assert "pause" in text.lower(), "setup.bat does not pause on failure (error would be unreadable)"


def test_setup_ps1_bat_lane_exit_signal():
    # The mirror of test_no_ungated_exit: the single gated exit must actually exist,
    # and the success/dry-run paths must set LASTEXITCODE=0 so the signal is never a
    # stale value from the user's session (#76 findings 2 + 12).
    text = read_text("setup.ps1")
    assert re.search(r"THOUGHTBORNE_FROM_BAT.*exit\s+\$Global:LASTEXITCODE", text), \
        "setup.ps1 has no THOUGHTBORNE_FROM_BAT-gated 'exit $Global:LASTEXITCODE' signal"
    assert re.search(r"\$Global:LASTEXITCODE\s*=\s*0", text), \
        "setup.ps1 never sets LASTEXITCODE=0 on success -- a stale value could leak (#76 finding 12)"


def test_inplace_wrapper_protected():
    # #157 (D-007): the paste-free in-place update must not overwrite the setup.bat
    # cmd.exe is still streaming by byte offset -- that would misparse its tail.
    # setup.ps1 skips setup.bat from the copy when the copy target is the script's
    # own folder ($PSScriptRoot == $installDir, the in-place lane). Drift alarm only
    # -- the real update-lane behavior is a sandbox / hands-on `test`-issue check.
    text = read_text("setup.ps1")
    assert "$PSScriptRoot" in text, "no $PSScriptRoot reference -- cannot detect the in-place lane"
    assert "ExcludeName" in text, "Copy-TreeWithDenylist has no ExcludeName exclusion path"
    assert re.search(r"@\(\s*'setup\.bat'\s*\)", text), \
        "setup.bat is not the excluded name on the in-place lane"


def test_gitignore_covers_sandbox_secrets():
    # The sandbox harness writes a real-key temp.env and per-run out-*/ folders into
    # the tracked sandbox/ dir, and a `local` run drops the dev build's setup.ps1 and
    # ZIP there. None are caught by the plain `.env` / `*.log` rules, so a stray
    # `git add -A` would stage the key unless pinned here (#76 finding 1).
    gi = (REPO / ".gitignore").read_text(encoding="utf-8")
    for pat in ("sandbox/temp.env", "sandbox/out-*", "sandbox/setup.ps1",
                "sandbox/setup.bat", "sandbox/thoughtborne.zip",
                "sandbox/*.local.wsb"):
        assert pat in gi, f".gitignore is missing {pat!r} -- a sandbox artifact could be committed"


# ======================================================================
# #181 sandbox install-verification harness (drift alarms -- behavior
# lives in the sandbox / hands-on, same as the rest of this file)
# ======================================================================

def test_wsb_template_portable():
    # The committed .wsb must ship portable -- no maintainer-specific absolute host
    # path, no __EDIT_ME__. run-sandbox.ps1 fills the real path into a %TEMP% copy
    # at run time; the tracked template carries only the placeholder token.
    wsb = read_text(WSB)
    assert "__EDIT_ME__" not in wsb, "sandbox .wsb still carries __EDIT_ME__"
    # [^<]* (not .*? with DOTALL): the class cannot span another tag, so a comment
    # that mentions the element cannot swallow the match -- robust by construction.
    m = re.search(r"<HostFolder>([^<]*)</HostFolder>", wsb)
    assert m, "sandbox .wsb has no <HostFolder> element"
    host = m.group(1).strip()
    assert not re.match(r"^[A-Za-z]:\\", host), \
        f"committed .wsb carries an absolute host path {host!r} -- must stay a placeholder"
    assert host == WSB_HOST_PLACEHOLDER, \
        f".wsb host folder is {host!r}, expected placeholder {WSB_HOST_PLACEHOLDER!r}"


def test_wsb_networking_default():
    # Drift alarm for the #181 E2E finding: the committed .wsb must declare
    # Networking=Default, never Enable. On the current Windows Sandbox Store app,
    # Enable silently breaks the LogonCommand / mapped-folder writeback (the sandbox
    # boots but never writes a verdict back to the host); Default gives the same
    # networking without the bug. A revert to Enable would reintroduce a verdictless,
    # hard-to-diagnose failure -- fail loudly here.
    wsb = read_text(WSB)
    assert "<Networking>Default</Networking>" in wsb, \
        "sandbox .wsb must declare <Networking>Default</Networking>"
    assert "<Networking>Enable</Networking>" not in wsb, \
        "sandbox .wsb declares Enable networking -- breaks the mapped-folder writeback on the current Store app; use Default"


def test_wsb_logoncommand_waits_for_mount():
    # Drift alarm (#181 E2E): the LogonCommand must WAIT for the mapped folder to
    # mount before running the driver. On the current Windows Sandbox Store app the
    # LogonCommand can fire before C:\thoughtborne-share is mounted; a bare -File
    # load of the driver then fails instantly with no retry, the sandbox boots but
    # never writes out-*/RESULT.txt. A revert to the bare form reintroduces that
    # silent, verdictless stall -- fail loudly here. Extract the <Command> so the
    # explanatory comment above it cannot satisfy the check.
    wsb = read_text(WSB)
    m = re.search(r"<Command>(.*?)</Command>", wsb, re.S)
    assert m, "sandbox .wsb has no <Command> in its LogonCommand"
    cmd = m.group(1)
    assert "verify-in-sandbox.ps1" in cmd, "LogonCommand does not run verify-in-sandbox.ps1"
    assert "Test-Path" in cmd and "Start-Sleep" in cmd, \
        "LogonCommand lacks the mapped-folder mount-wait poll loop -- races the mount, no verdict"


def test_wsb_well_formed_xml():
    # Drift alarm (#181): the committed .wsb must be well-formed XML. The current
    # Windows Sandbox Store app parses it with a strict parser and rejects invalid
    # XML -- e.g. a `--` inside a comment, which XML forbids -- reporting the
    # rejection only as a GUI dialog that an automated/scripted run never sees, so
    # the sandbox never boots and the run stays verdictless. expat (stdlib
    # ElementTree) enforces the same rules, so a real parse here catches it in-test.
    try:
        ET.parse(str(REPO / WSB))
    except ET.ParseError as e:
        raise AssertionError(f"sandbox .wsb is not well-formed XML: {e}")


def test_sandbox_scripts_ascii():
    # House style: every committed sandbox script stays ASCII / no BOM, like setup.ps1.
    for name in (VERIFY, LAUNCHER, WSB):
        data = read_bytes(name)
        for bom in _BOMS:
            assert not data.startswith(bom), f"{name}: starts with a BOM"
        bad = [i for i, b in enumerate(data) if b >= 0x80]
        assert not bad, f"{name}: non-ASCII byte(s) at offset(s) {bad[:5]}"


def test_sandbox_launcher_present_and_safe():
    # The host launcher exists and only STARTS the throwaway sandbox: it references
    # Windows Sandbox and names verify-in-sandbox.ps1 (the driver it splices args
    # into). Host-safety -- it must never CALL the installer on the host -- is
    # carried by review + the launcher's structure; a narrow negative check backs
    # it up without tripping on comments or the local-mode presence probe.
    text = read_text(LAUNCHER)
    assert "WindowsSandbox" in text, "launcher does not start Windows Sandbox"
    assert "verify-in-sandbox.ps1" in text, \
        "launcher does not reference the in-sandbox driver"
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("#"):
            continue                      # comments may name setup.ps1
        assert not re.search(r"(&\s*|Start-Process\s+|-File\s+|-FilePath\s+)\S*setup\.ps1", s), \
            f"launcher appears to run the installer on the host: {s!r}"


def test_verify_threads_version():
    # The in-sandbox driver threads a release version so a pre-release can be tested
    # (D-006): it exports THOUGHTBORNE_VERSION and builds a versioned release URL,
    # not only latest/download.
    text = read_text(VERIFY)
    assert "THOUGHTBORNE_VERSION" in text, "driver never sets THOUGHTBORNE_VERSION"
    assert "releases/download/" in text, "driver builds no versioned release URL"


def test_launcher_local_refuses_other_states():
    # #307: a PASS must never stand for another state than the current commit. Before
    # anything starts, `local` refuses -Version (it would be ignored) and a dev build
    # whose stamp is not the commit HEAD's reflog ends on, and it takes the installer
    # out of the very ZIP it checked.
    code = "\n".join(ps_code_lines(LAUNCHER))
    block = code[code.index("if ($Mode -eq 'local') {"):code.index("Start-Process -FilePath $sandboxExe")]
    assert re.search(r"if \(\$Version\) \{[^}]*\bexit 1\b", block), \
        "local mode does not refuse -Version -- the run would test the dev build under a release's name"
    assert re.search(r'if \(\$devVersion -notlike "\*\+dev\.\$head"\) \{[^}]*\bexit 1\b', block), \
        "local mode does not refuse a dev build of another commit"
    head = re.search(r"'\.git\\logs\\HEAD'\) -Tail 1 .*\n.*\$headLine -match '([^']+)'", block)
    assert head and re.findall(head[1], "1111111aaa 2222222bbb Name") == ["2222222"], \
        "the current commit is no longer the new id (the second one) on the last line of HEAD's reflog"
    assert "OpenRead($localZip)" in block and "$archive.GetEntry('setup.ps1')" in block, \
        "setup.ps1 does not come out of the checked ZIP -- installer and code could be from two builds"


def test_verify_local_installs_dev_build():
    # #307: without -Zip, setup.ps1 is a normal release install by design, so a lost
    # argument would grade the published code as if it were this checkout. And the
    # verdict names the version it reads back from the installation.
    lines = ps_code_lines(VERIFY)
    runs = [ln for ln in lines if "-File $localSetup" in ln]
    assert len(runs) == 1 and "-Zip (Join-Path $Share 'thoughtborne.zip')" in runs[0], \
        f"the driver's local mode does not hand setup.ps1 the dev build's ZIP: {runs}"
    assert any("$pyproject = " in ln and "$InstallDir 'pyproject.toml'" in ln for ln in lines), \
        "the driver no longer reads the version back from the installation"
    for verdict in ("PASS", "PARTIAL"):
        ends = [ln for ln in lines if f"Write-Result '{verdict}'" in ln]
        assert ends and all("installed $installed to" in ln for ln in ends), \
            f"the {verdict} detail does not name the installed version: {ends}"


# ======================================================================
# #191 sandbox harness polish: a self-test injection lane that depends on
# nothing being present in the image, the settings-window lane, and the
# launcher's boot probe + cleanup. Static, like everything above -- the
# real behavior is a sandbox run.
# ======================================================================

def test_wsb_clipboard_disabled():
    # #191/#225: host<->sandbox clipboard sharing stays OFF. The sandbox's msrdc
    # clipboard sync is the contention source behind the #225 silent paste miss, so
    # a verification run must never be able to disturb dictation on the host. The
    # regression to catch is someone "restoring the default" -- Default is what turns
    # sharing back on (Enable is not even a valid value, but pin it too so a plausible
    # hand-edit fails here rather than in a GUI dialog no automated run sees).
    wsb = read_text(WSB)
    assert "<ClipboardRedirection>Disable</ClipboardRedirection>" in wsb, \
        "sandbox .wsb must declare <ClipboardRedirection>Disable</ClipboardRedirection>"
    for bad in ("<ClipboardRedirection>Default</ClipboardRedirection>",
                "<ClipboardRedirection>Enable</ClipboardRedirection>"):
        assert bad not in wsb, \
            f"sandbox .wsb declares {bad} -- host clipboard sharing is back on and a run can disturb dictation on the host"


def test_verify_injection_is_compiler_free():
    # #191: the primary key-injection route must need nothing on disk. Add-Type
    # compiles C# with csc.exe from the .NET Framework directory, which a trimmed
    # sandbox image need not carry; DefinePInvokeMethod on a Reflection.Emit type
    # declares the same user32!keybd_event binding in memory. Keep BOTH (they fail
    # under disjoint conditions) but never collapse back to Add-Type alone.
    code = "\n".join(ps_code_lines(VERIFY))
    assert "DefineDynamicAssembly" in code and "DefinePInvokeMethod" in code, \
        "the driver has no compiler-free (Reflection.Emit) key-injection route -- a sandbox image without csc.exe cannot fire the self-test"


def test_verify_notepad_is_optional():
    # THE #191 root cause. An unguarded `Start-Process notepad.exe` is what made both
    # #181 E2E runs land PARTIAL: the image carries no Notepad, Start-Process threw
    # instantly, and the self-test was never fired. Notepad is a NICETY (it makes the
    # inserted text visible in the screenshot) -- it must never be able to fail a run.
    # Comment lines are dropped first, so a comment about the old bug can neither
    # satisfy nor trip this.
    code = ps_code_lines(VERIFY)
    for i, line in enumerate(code):
        if not re.search(r"Start-Process\s+notepad", line, re.I):
            continue
        window = "\n".join(code[max(0, i - 6):i + 1])
        assert "Get-Command notepad.exe" in window, \
            f"line {line.strip()!r} starts Notepad without a preceding presence probe -- an image without Notepad fails the whole self-test lane (#191)"
        assert re.search(r"\btry\s*\{", window), \
            f"line {line.strip()!r} starts Notepad outside a try -- a throw here must never cost the self-test (#191)"


def test_verify_reports_injection_route():
    # #191: every run must state, in one token, which injection mechanism carried it
    # -- otherwise the next failure produces another hypothesis instead of a fact.
    # And an image supporting no route at all is a NAMED outcome, not an exception
    # string caught somewhere downstream.
    code = "\n".join(ps_code_lines(VERIFY))
    assert "injection-route=" in code, \
        "the driver's result detail carries no injection-route= token"
    assert "no key-injection route available" in code, \
        "the driver has no explicit 'no injection route' message -- an unusable image would surface as a stray caught exception"


def test_verify_settings_lane_present():
    # #191 settings-window lane: press Ctrl+Alt+G, wait for the window to report its
    # first paint, photograph the desktop. Two details are load-bearing and easy to
    # lose in a cleanup: the chord is parsed for the open_settings ACTION (not a
    # hard-coded key), and the tool legitimately IGNORES the press while the
    # self-test's insert is still pending (#196), so the refusal line must be
    # tolerated and the press retried rather than graded as a failure.
    code = "\n".join(ps_code_lines(VERIFY))
    assert "'open_settings'" in code, "the driver does not parse the open_settings chord from the log"
    assert "Opened the settings app" in code, "the driver never waits for the settings-open confirmation"
    assert "Settings not opened" in code, \
        "the driver does not tolerate the #196 insertion-pending refusal -- a swallowed press would be graded as a failure"
    assert "[SETTINGS] visible:" in code, "the driver never waits for the settings app's first-paint line"
    assert "Save-Screenshot 'settings'" in code, "the driver captures no settings screenshot"

    # The mirror image of that tolerance: 'Could not open the settings app' is a HARD
    # state (script missing / launch threw), which no further chord can change. It must
    # END the retry loop, not feed it -- otherwise a broken settings app costs the run
    # two more 20 s windows and says so only at the end.
    lines = ps_code_lines(VERIFY)
    hard = [i for i, ln in enumerate(lines) if "Could not open the settings app" in ln]
    assert hard, "the driver does not detect the hard 'could not open' state at all"
    assert any("$settingsHardFail = $true" in ln for ln in lines[hard[0]:hard[0] + 4]), \
        "the hard 'could not open the settings app' branch does not raise the hard-failure flag"
    loop = re.search(r"for\s*\(\s*\$attempt[^)]*\)", "\n".join(lines))
    assert loop and "$settingsHardFail" in loop.group(0), \
        f"the settings retry loop is not gated on the hard-failure flag: {loop.group(0) if loop else None!r} -- a missing settings app would still be retried"


def test_settings_checklist_present():
    # #191: the repo carries the CONTRACT for grading the settings screenshot (the
    # harness cannot grade a picture), and the launcher points at it. Pin both, so
    # the pointer cannot rot away from the file or the other way round.
    data = read_bytes(CHECKLIST)
    for bom in _BOMS:
        assert not data.startswith(bom), f"{CHECKLIST}: starts with a BOM"
    bad = [i for i, b in enumerate(data) if b >= 0x80]
    assert not bad, f"{CHECKLIST}: non-ASCII byte(s) at offset(s) {bad[:5]}"
    text = data.decode("ascii")
    assert "SETTINGS-SHOT.txt" in text, "the checklist does not name the verdict file"
    for token in ("PASS", "FAIL", "UNSURE"):
        assert token in text, f"the checklist does not name the {token} verdict token"
    assert "#227" in text, \
        "the checklist lost the stray-console item (#227) -- the one regression class only a screenshot catches"
    assert "settings-shot-checklist.md" in read_text(LAUNCHER), \
        "run-sandbox.ps1 does not point at the checklist -- a graded run would need the reader to find it"


def test_launcher_boot_probe():
    # #191: the launcher must notice within minutes that no sandbox came up, instead
    # of sitting out the full result timeout. A rejected .wsb is reported only as a
    # GUI dialog an automated run never sees.
    text = read_text(LAUNCHER)
    assert "$BootTimeoutSec" in text, "the launcher has no -BootTimeoutSec boot probe"
    assert re.search(r"\$exitCode\s*=\s*6", text), "the launcher never emits exit code 6 (sandbox never came up)"
    assert re.search(r"#.*\b6\b.*never came up", text), \
        "exit code 6 is not documented in the launcher header -- an undocumented exit code is a silent contract"
    # The interesting half: WSL2 runs on the same Hyper-V worker process, so vmwp and
    # vmmem* are alive on this machine with NO sandbox running (verified 2026-08-27).
    # A probe keyed on them would report "booted" always.
    for line in ps_code_lines(LAUNCHER):
        assert not re.search(r"vmwp|vmmem", line, re.I), \
            f"the launcher keys on a Hyper-V worker process: {line.strip()!r} -- WSL2 keeps those alive, so the probe would always claim the sandbox booted"

    # And where wsb.exe exists, the process names prove nothing either (#307): the
    # launcher's own `wsb list` starts a WindowsSandboxServer. They may only be asked
    # in the else branch; the id query before it runs a second time before giving up.
    code = "\n".join(ps_code_lines(LAUNCHER))
    probe = re.search(r"if \(Get-Command 'wsb\.exe'[^\n]*\) \{\n(.*?)\n        \} else \{\n(.*?)\n        \}",
                      code, re.S)
    assert probe, "the boot probe no longer tells a box with wsb.exe from one without"
    # Two mentions in the whole script: the definition and that one call.
    assert code.count("Get-SandboxProcesses") == 2 and "Get-SandboxProcesses" in probe.group(2), \
        "the boot probe counts WindowsSandbox* processes although wsb.exe exists -- a failed start would read as a slow one"
    assert probe.group(1).count("Get-SandboxIds") == 2 and "Start-Sleep" in probe.group(1), \
        "one failed `wsb list` is enough for NO BOOT -- the cleanup could then stop a healthy sandbox"

    # ...and the other half: the boot window is a FAIL-FAST window, never a kill
    # deadline. The .wsb's own mapped-folder wait can eat most of it before the driver
    # gets to run, so a single-stage probe that stops the VM when the window expires
    # would behead healthy slow runs. Two stages: exit 6 straight away when nothing is
    # alive, otherwise a second wait on the same out-* signal bounded by the run's
    # overall budget, and only then exit 6.
    assert re.search(r"\$bootGraceDeadline\s*=\s*\$startedAt\.AddSeconds\(\s*\$BootTimeoutSec\s*\+\s*\$ResultTimeoutSec\s*\)", code), \
        "the launcher has no grace deadline derived from both timeouts -- the wait after a slow boot has nothing to bound it"
    grace = code.find("while ((Get-Date) -lt $bootGraceDeadline)")
    assert grace > 0, "the launcher has no second-stage wait bounded by the grace deadline"
    sixes = [m.start() for m in re.finditer(r"\$exitCode\s*=\s*6", code)]
    assert len(sixes) == 2 and sixes[0] < grace < sixes[1], \
        ("exit 6 is not two-staged: it must fire immediately when NO sandbox is alive and only "
         "after the grace wait when one is -- as written, a slow but healthy sandbox can be stopped mid-run")
    # And the result window still starts when the driver signalled life: trimming it by
    # the grace already spent would turn a slow start into a false TIMEOUT instead.
    assert re.search(r"\$deadline\s*=\s*\(Get-Date\)\.AddSeconds\(\$ResultTimeoutSec\)", code), \
        "the result-poll deadline is no longer a full -ResultTimeoutSec from the moment of boot"


def test_launcher_cleanup_scoped():
    # #191: an unattended run must leave no orphan VM -- and must never stop a sandbox
    # it did not start. The scoping rests on a PRE-launch id snapshot, and the stop
    # must sit in a finally so it also runs on the timeout and no-boot paths.
    text = read_text(LAUNCHER)
    assert "[switch]$KeepSandbox" in text, "the launcher has no -KeepSandbox opt-out"
    for marker in ("$preIds = @(Get-SandboxIds)", "Start-Process -FilePath $sandboxExe",
                   "} finally {"):
        assert marker in text, f"the launcher lost {marker!r} -- the scoped-cleanup contract cannot hold without it"
    snapshot_idx = text.index("$preIds = @(Get-SandboxIds)")
    launch_idx = text.index("Start-Process -FilePath $sandboxExe")
    assert snapshot_idx < launch_idx, \
        "the sandbox-id snapshot is taken AFTER the launch -- cleanup could then stop a sandbox this run did not start"

    # Anchor on the REAL call site, and follow the variable it stops: `stop --id` also
    # appears in the -KeepSandbox hint text a few lines above, and anchoring there put
    # the whole HOST.txt block (which filters ids for a different purpose) inside the
    # searched window -- so the filter could be deleted from the stop itself and this
    # guard stayed green. Derive it instead: stop -> loop variable -> collection ->
    # that collection's assignment.
    code = "\n".join(ps_code_lines(LAUNCHER))
    stop_m = re.search(r"&\s*\$wsb\.Source\s+stop\s+--id\s+\$(\w+)", code)
    assert stop_m, "the launcher has no `& $wsb.Source stop --id $<var>` call -- an unattended run would leave the VM running"
    assert code.index("} finally {") < stop_m.start(), \
        "the sandbox stop is not inside the finally -- a timeout or no-boot path would leave the VM running"
    loop_m = re.search(r"foreach\s*\(\s*\$" + stop_m.group(1) + r"\s+in\s+\$(\w+)\s*\)", code)
    assert loop_m, \
        f"the stop's ${stop_m.group(1)} does not come from a foreach -- cannot tell which ids it would stop"
    assign_m = re.search(r"\$" + loop_m.group(1) + r"\s*=\s*(.+)", code)
    assert assign_m, f"the stopped collection ${loop_m.group(1)} is never assigned in the launcher"
    assert "$preIds -notcontains" in assign_m.group(1), \
        (f"the stopped ids (${loop_m.group(1)}) are not filtered against the pre-launch snapshot: "
         f"{assign_m.group(1).strip()!r} -- the cleanup could stop a sandbox this run did not start")


def test_sandbox_files_cite_no_source_lines():
    # #191 (folds in the 2026-08-16 doc report): the harness comments used to cite
    # tool sources by LINE NUMBER (thoughtborne.py:2565, hotkey_manager.py:328) and
    # every one of them had rotted. Cite the behavior and the issue instead -- the
    # content coupling guards below are what keep the harness honest, and unlike a
    # line number they cannot go stale in silence.
    for name in (VERIFY, LAUNCHER, WSB):
        for m in re.finditer(r"\w+\.py:\d+", read_text(name)):
            raise AssertionError(
                f"{name} cites {m.group(0)!r} -- a source line number rots on the next commit; "
                "name the logged string or the issue instead")
    for name in SANDBOX_DOCS:
        for m in re.finditer(r"\w+\.py:\d+", (REPO / name).read_text(encoding="utf-8")):
            raise AssertionError(f"{name} cites {m.group(0)!r} -- see above")


def test_verify_needles_match_the_tool():
    # THE coupling guard (#191). The driver polls the tool's log for fixed strings and
    # parses its hotkey-registration line. A silent rename on the tool side used to
    # cost a 60 s hang and a PARTIAL graded for the wrong reason -- with no test going
    # red anywhere. Assert both directions: the driver really polls for each string,
    # and the source that produces it still writes it.
    driver = "\n".join(ps_code_lines(VERIFY))
    tb = read_source("thoughtborne.py")
    for needle in ("All hotkeys registered successfully",
                   "Test transcription successful",
                   "Test: no transcription received",
                   "Test file not found",
                   "Opened the settings app",
                   "Settings not opened",
                   "Could not open the settings app"):
        assert needle in driver, \
            f"the needle list here names {needle!r}, which the driver no longer polls for -- update the list with the lane"
        assert needle in tb, \
            f"the driver polls for {needle!r}, which thoughtborne.py no longer logs -- the harness would hang and grade PARTIAL for the wrong reason"

    # The registration line the chord is parsed out of, as the tool actually builds it.
    tpl = "  Registered: {hotkey_str} -> {name} (id={hotkey_id}, mod=0x{modifiers:04X}, vk=0x{vk_code:02X})"
    assert tpl in read_source("hotkey_manager.py"), \
        "hotkey_manager.py no longer logs the exact 'Registered: ... (id=, mod=0x, vk=0x)' line the driver parses its chord out of"

    # ...and the driver's fenced regex really matches a line rendered from it.
    m = re.search(r"#\s*HOTKEY-REGEX-BEGIN(.*?)#\s*HOTKEY-REGEX-END", read_text(VERIFY), re.S)
    assert m, "HOTKEY-REGEX-BEGIN/END sentinels not found in the driver"
    lit = re.search(r"'([^']*)'", m.group(1))
    assert lit, "no single-quoted regex literal between the HOTKEY-REGEX sentinels"
    sample = tpl.format(hotkey_str="ctrl+alt+t", name="test_transcription",
                        hotkey_id=7, modifiers=0x4003, vk_code=0x54)
    hit = re.search(lit.group(1).format("test_transcription"), sample)
    assert hit, f"the driver's hotkey regex does not match the line the tool writes: {sample!r}"
    assert int(hit.group(1), 16) == 0x4003 and int(hit.group(2), 16) == 0x54, \
        "the driver's hotkey regex matches but captures the wrong modifier/VK groups -- it would inject the wrong chord"


def test_verify_settings_visible_needle():
    # Same coupling logic as above for the settings lane: the driver waits for the
    # settings app's first-paint line, which settings_visibility.format_visible_line
    # is the single source of. Render one and assert the needle is really in it.
    import settings_visibility

    m = re.search(r"#\s*SETTINGS-VISIBLE-NEEDLE-BEGIN(.*?)#\s*SETTINGS-VISIBLE-NEEDLE-END",
                  read_text(VERIFY), re.S)
    assert m, "SETTINGS-VISIBLE-NEEDLE-BEGIN/END sentinels not found in the driver"
    lit = re.search(r"'([^']*)'", m.group(1))
    assert lit, "no single-quoted needle between the SETTINGS-VISIBLE-NEEDLE sentinels"
    line = settings_visibility.format_visible_line(
        "2026-08-27 12:00:00", 0.05, 3.10, 1, "Y", "900x700+10+10", "settings")
    assert lit.group(1) in line, \
        f"the driver waits for {lit.group(1)!r}, which the settings app no longer writes: {line.strip()!r}"


# ======================================================================
# #209 uninstall story: per-user Apps-list registration (setup.ps1) +
# the GUI uninstaller (uninstall.ps1). Static drift alarms -- the real
# registry write and removal are hands-on / sandbox, like the rest here.
# ======================================================================

def test_uninstall_ascii_only_no_bom():
    # #209: the new uninstaller holds the same ASCII/no-BOM invariant as setup.ps1
    # (it ships as a release-ZIP file and is edited by hand -- keep it 7-bit ASCII).
    data = read_bytes(UNINSTALL)
    for bom in _BOMS:
        assert not data.startswith(bom), f"{UNINSTALL}: starts with a BOM ({bom!r})"
    bad = [i for i, b in enumerate(data) if b >= 0x80]
    assert not bad, f"{UNINSTALL}: non-ASCII byte(s) at offset(s) {bad[:5]}"


def test_registry_write_present():
    # setup.ps1 registers a per-user Apps-list entry with registry cmdlets (never a
    # file write), pointing the uninstall command at uninstall.ps1.
    text = read_text("setup.ps1")
    assert r"\Uninstall\Thoughtborne" in text, "no HKCU Uninstall\\Thoughtborne registry key"
    assert "DisplayName" in text, "registry entry sets no DisplayName"
    assert "UninstallString" in text, "registry entry sets no UninstallString"
    assert "New-ItemProperty" in text, "registry write is not cmdlet-based (New-ItemProperty)"
    assert "New-Item -Path" in text, "registry key is not created with New-Item"
    assert "uninstall.ps1" in text, "uninstall string does not reference uninstall.ps1"


def test_registry_quiet_lane_silent():
    # The automation/winget lane (QuietUninstallString) exists and carries -Silent
    # -- and NO delete-data flag, so it can never remove user data (D-011).
    text = read_text("setup.ps1")
    assert "QuietUninstallString" in text, "no QuietUninstallString for the automation lane"
    assert re.search(r"\$qStr\s*=\s*'[^']*-Silent", text), \
        "the quiet uninstall string is not built as the uninstall string + -Silent"


def test_registry_write_dryrun_gated():
    # The registry step is reachable behind a $DryRun gate (it prints a plan line
    # and writes nothing on dry-run), keeping test_dryrun_present satisfied.
    text = read_text("setup.ps1")
    assert "[dry-run] would register" in text, \
        "registry helper prints no '[dry-run] would register' line -- not DryRun-gated"
    gates = len(re.findall(r"if\s*\(\s*\$DryRun\s*\)", text))
    assert gates >= 4, f"expected several $DryRun-gated side effects, found {gates}"


def test_setup_shortcut_and_registry_failures_wrapped():
    # #244: steps 7 and 7b are wrapped at their call sites -- a COM failure while
    # creating the shortcuts or an (escalated) registry failure while registering the
    # Apps-list entry must WARN and carry on, never reach the outer catch that prints
    # ERROR and sets exit 1. Two SEPARATE try/catch blocks, so a failed shortcut
    # cannot take the registration down with it. Comment lines are dropped first, so a
    # comment naming try/catch can never satisfy this.
    code = "\n".join(ps_code_lines("setup.ps1"))
    flags = {
        "New-ThoughtborneShortcuts": "$shortcutFailed",
        "Write-UninstallRegistryEntry": "$registryFailed",
    }
    for call, flag in flags.items():
        m = re.search(
            r"try\s*\{\s*" + call
            + r"\s+-InstallDir\s+\$installDir\s+-DryRun:\$DryRun"
            + r"\s*\}\s*catch\s*\{((?:[^{}]|\{\d+\})*)\}",
            code)
        assert m, f"the {call} call is not wrapped in its own try/catch (#244)"
        body = m.group(1)
        assert "WARNING" in body, f"the {call} catch prints no WARNING"
        assert flag + " = $true" in body, \
            f"the {call} catch does not set {flag} for the closing lines"
        assert not re.search(r"\breturn\b|\bexit\b|\bthrow\b", body), \
            f"the {call} catch does not carry on -- it returns/exits/throws"
        assert "LASTEXITCODE" not in body, \
            f"the {call} catch sets an exit code -- a warning must not fail the install"
    # ...and the closing text is driven by those flags instead of a flat success.
    assert re.search(r"if\s*\(\s*\$shortcutFailed\s+-or\s+\$registryFailed\s*\)", code), \
        "the closing text does not branch on the failure flags (#244)"
    # #264: a .lnk that silently did not appear has to reach that catch as well.
    assert re.search(r"if \(-not \(Test-Path -LiteralPath \$lnk\)\) \{ throw ", code), \
        "a shortcut that did not appear does not throw, so setup reports plain success"
    for needle in ("no Start-menu shortcut", "Installed apps"):
        assert needle in code, f"the closing warnings do not name {needle!r}"


def test_setup_registry_cmdlets_error_action_stop():
    # #244: registry-provider errors are NON-terminating by default (they write a red
    # record and execution continues), so without -ErrorAction Stop the step-7b catch
    # would never fire and a failed registration would still end in a clean closing
    # line. Scoping on $regPath keeps step 5's New-Item -ItemType Directory calls out.
    reg_lines = [ln for ln in ps_code_lines("setup.ps1")
                 if re.search(r"New-Item(?:Property)?\s+-Path\s+\$regPath\b", ln)]
    assert len(reg_lines) >= 4, \
        f"expected the key creation plus the property writes aimed at $regPath, found {len(reg_lines)}"
    assert any(re.search(r"New-Item\s+-Path", ln) for ln in reg_lines), \
        "the registry key creation (New-Item -Path $regPath) is missing"
    assert any("New-ItemProperty" in ln for ln in reg_lines), \
        "the registry property writes (New-ItemProperty) are missing"
    for ln in reg_lines:
        assert "-ErrorAction Stop" in ln, \
            f"registry cmdlet without -ErrorAction Stop (the catch would never fire): {ln.strip()}"


def test_displayversion_from_pyproject():
    # DisplayVersion reflects the INSTALLED pyproject.toml, not a hardcoded literal:
    # it is assigned the parsed $ver, and a  version = "..."  regex parse is present.
    text = read_text("setup.ps1")
    assert "DisplayVersion" in text, "registry entry sets no DisplayVersion"
    assert re.search(r"DisplayVersion'?\s*\]?\s*=\s*\$ver", text), \
        "DisplayVersion is not set from the parsed $ver (a version literal would be wrong)"
    assert "pyproject.toml" in text, "version is not read from pyproject.toml"
    assert r'version\s*=\s*"' in text, "no  version = \"...\"  regex parse of pyproject.toml"


def test_displayicon_real_path():
    # DisplayIcon points at the real shipped icon, and that asset exists in the tree
    # (test_app_icon.py checks what the file contains and who else loads it).
    text = read_text("setup.ps1")
    assert "DisplayIcon" in text, "registry entry sets no DisplayIcon"
    assert r"assets\logo\thoughtborne.ico" in text, \
        "DisplayIcon does not reference the real assets\\logo\\thoughtborne.ico"
    assert (REPO / "assets" / "logo" / "thoughtborne.ico").exists(), \
        "assets/logo/thoughtborne.ico is missing from the tree"


def test_shortcut_icon_migration():
    # An in-place update skips a shortcut whose target and arguments already match --
    # so an install from before D-016 would keep the retired favicon.ico forever.
    # The one sanctioned exception: that icon, and only that icon, is moved in place.
    text = read_text("setup.ps1")
    assert "IconLocation -like '*\\assets\\logo\\favicon.ico*'" in text, \
        "setup.ps1 does not migrate a shortcut still pointing at the retired favicon.ico (D-016)"
    assert "$existing.IconLocation = $icon + ',0'" in text and "$existing.Save()" in text, \
        "the favicon.ico migration does not rewrite the existing shortcut's icon in place"


def test_uninstall_keeplist_covers_user_data_excludes_venv():
    # The data-safety spine (D-011), mirror of test_denylist_covers_user_data: the
    # uninstaller's keep-list keeps every user-data name AND removes .venv
    # (rebuildable tooling) and .env.example (a shipped template).
    text = read_text(UNINSTALL)
    m = re.search(r"#\s*KEEPLIST-BEGIN(.*?)#\s*KEEPLIST-END", text, re.S)
    assert m, "KEEPLIST-BEGIN/END sentinels not found in uninstall.ps1"
    globs = re.findall(r"'([^']+)'", m.group(1))
    assert globs, "no keep-list patterns parsed between the sentinels"
    user_data = [".env", ".env.local", ".env.dev.local",
                 "personal_settings.json",
                 "personal_settings.backup-2026-09-19_120000.json",  # D-026 backups
                 "runtime_state.json", "history",
                 "thoughtborne.log", "thoughtborne.log.1",
                 "voice_archive", "text_archive"]
    for path in user_data:
        assert any(fnmatch(path, g) for g in globs), \
            f"user-data name {path!r} matched no keep glob {globs}"
    assert not any(fnmatch(".venv", g) for g in globs), \
        f".venv is caught by a keep glob {globs} -- it must be removed with the app"
    assert not any(fnmatch(".env.example", g) for g in globs), \
        f".env.example is caught by a keep glob {globs} -- the template must go with the app"


def test_uninstall_removes_registry_key():
    # The uninstaller deletes its own HKCU Uninstall\Thoughtborne key -- the launch
    # is fire-and-forget, so the entry vanishes only when the uninstaller removes it.
    text = read_text(UNINSTALL)
    assert r"\Uninstall\Thoughtborne" in text, "uninstaller names no Uninstall\\Thoughtborne key"
    assert re.search(r"Remove-Item\s+-LiteralPath\s+\$RegPath", text), \
        "uninstaller does not Remove-Item its own registry key"


def test_uninstall_removes_shortcuts():
    # Compare the parsed names, not substrings: 'Thoughtborne.lnk' is contained in
    # 'Startup\Thoughtborne.lnk' (the user's autostart copy, #185), so a substring
    # search would not notice that one of the two is gone.
    code = "\n".join(ps_code_lines(UNINSTALL))
    m = re.search(r"^function Remove-Shortcuts \{(.*?)^\}", code, re.S | re.M)
    assert m, "function Remove-Shortcuts not found in uninstall.ps1"
    body = m.group(1)
    m = re.search(r"foreach\s*\(\$lnkName\s+in\s+@\((.*?)\)\)", body, re.S)
    assert m, "Remove-Shortcuts: the list of shortcut names was not found"
    found = set(re.findall(r"'([^']+)'", m.group(1)))
    expected = {"Thoughtborne.lnk", "Thoughtborne Settings.lnk", r"Startup\Thoughtborne.lnk"}
    assert found == expected, (f"Remove-Shortcuts: missing {sorted(expected - found)}, "
                               f"unexpected {sorted(found - expected)}")
    assert r"Start Menu\Programs" in body, "uninstaller does not target the Start-menu folder"
    assert "Remove-Item" in body, "uninstaller has no Remove-Item for the shortcuts"


def test_uninstall_running_guard():
    # The running guard uses the log heartbeat (like setup.ps1), points at the
    # Ctrl+Alt+4 exit, and NEVER kills the tool.
    _check_running_condition(UNINSTALL)
    text = read_text(UNINSTALL)
    assert "thoughtborne.log" in text, "running guard: no log reference"
    assert "Program ended" in text, "running guard: no 'Program ended' check"
    assert "LastWriteTime" in text, "running guard: no mtime/heartbeat check"
    assert "Ctrl+Alt+4" in text, "running guard does not point at the Ctrl+Alt+4 exit"
    for banned in ("Stop-Process", "taskkill"):
        assert banned not in text, f"uninstaller must never kill the tool (found {banned})"
    assert not re.search(r"Get-Process[^\n]*\|\s*Stop", text), \
        "uninstaller pipes Get-Process into a stop -- it must never kill the tool"


def test_uninstall_self_copy_temp():
    # Self-copy to %TEMP% + relaunch, threading the captured -InstallDir so a future
    # refactor can't reintroduce the hardcoded-install-dir bug the plan fixed.
    text = read_text(UNINSTALL)
    assert "$env:TEMP" in text, "uninstaller does not stage a copy in %TEMP%"
    assert re.search(r"\[switch\]\s*\$FromTemp", text), "no -FromTemp switch to mark the temp copy"
    assert re.search(r"Start-Process\s+-FilePath\s+'powershell", text), \
        "uninstaller does not relaunch via Start-Process powershell.exe"
    # The captured install dir is threaded into the relaunch as a quoted -InstallDir
    # argument, fed from $InstallDir (guards against the hardcoded-path bug and the
    # array-join-no-quote Start-Process footgun on a space-bearing install path).
    assert '-InstallDir "{1}"' in text and re.search(r"-f\s+\$tmpScript\s*,\s*\$InstallDir", text), \
        "the relaunch does not thread the captured -InstallDir (quoted, from $InstallDir)"


def test_uninstall_console_hidden():
    text = read_text(UNINSTALL)
    assert "-WindowStyle Hidden" in text, "uninstaller launch is not -WindowStyle Hidden"
    assert "ShowWindow" in text and "GetConsoleWindow" in text, \
        "uninstaller does not hide its own console (ShowWindow/GetConsoleWindow)"


def test_uninstall_leaves_uv_untouched():
    # Negative: the uninstaller must never remove uv or its managed Python (shared
    # per-user tooling outside the install dir). Only the in-dir .venv goes.
    text = read_text(UNINSTALL)
    for banned in ("uv.exe", r".local\bin", r"%USERPROFILE%\.local", "uv python"):
        assert banned not in text, \
            f"uninstaller references uv-managed tooling ({banned!r}) -- it must stay untouched"


def test_uninstall_silent_keeps_data():
    # Checkbox variant (D-011): the delete branch is gated on BOTH (-not $Silent)
    # and the checkbox state; the checkbox is created UNCHECKED; and the -Silent
    # lane never builds the checkbox (Show-ConfirmDialog is only called under a
    # -not $Silent guard), so an automated/silent uninstall can never delete data.
    text = read_text(UNINSTALL)
    assert "New-Object System.Windows.Forms.CheckBox" in text, "no opt-in delete checkbox"
    assert re.search(r"\$chk\.Checked\s*=\s*\$false", text), \
        "the delete checkbox does not default to unchecked (Checked = $false)"
    assert re.search(r"\$deleteUserData\s*=\s*\$false", text), \
        "the delete flag is not initialized to $false"
    # Anchor on the delete-branch IF-STATEMENT, not a bare  (-not $Silent) -and
    # $deleteUserData  substring: FIX 2 added an assignment  $userDataRemoved =
    # ((-not $Silent) -and $deleteUserData)  further down, so a substring match would
    # re-satisfy here even if the real  if ((-not $Silent) -and $deleteUserData)  gate
    # were weakened to  if ($deleteUserData) . The  if (  prefix pins the gate itself.
    assert re.search(r"if\s*\(\s*\(\s*-not\s+\$Silent\s*\)\s*-and\s+\$deleteUserData\s*\)", text), \
        "the delete branch (if-statement) is not gated on both (-not $Silent) and the checkbox state"
    assert text.count("New-Object System.Windows.Forms.CheckBox") == 1, \
        "the checkbox is built in more than one place -- can't prove the silent lane skips it"
    call_idx = text.index("Show-ConfirmDialog -Dir")
    guard_idx = text.rindex("if (", 0, call_idx)
    assert "-not $Silent" in text[guard_idx:call_idx], \
        "the confirmation dialog is not guarded by -not $Silent -- the silent lane could build it"


def test_uninstall_delete_flag_assignment_exclusivity():
    # Z1 (#209): a later-added unconditional  $deleteUserData = $true  outside the
    # silent guard would silently defeat the data-safety gate and pass every other
    # test. Pin it: EXACTLY two assignments to $deleteUserData -- the $false init and
    # the one derived from the confirm dialog ($answer.DeleteData). (?!=) excludes a
    # comparison; PowerShell has no ==, so this is belt-and-suspenders.
    text = read_text(UNINSTALL)
    assigns = re.findall(r"\$deleteUserData\s*=(?!=)", text)
    assert len(assigns) == 2, \
        f"expected exactly two $deleteUserData assignments (init + checkbox result), found {len(assigns)}"
    assert re.search(r"\$deleteUserData\s*=\s*\$false", text), \
        "the delete flag is not initialized to $false"
    assert re.search(r"\$deleteUserData\s*=\s*\$answer\.DeleteData", text), \
        "the delete flag is not set from the confirm dialog's $answer.DeleteData"


def test_uninstall_checkbox_checked_assignment_exclusivity():
    # Z3 (#209), analog of the $deleteUserData exclusivity: a later-added second
    #  $chk.Checked = $true  (e.g. a "remember my last choice" feature) would win by
    # last-assignment and default the delete checkbox CHECKED -- a pure Enter/click-
    # through would then delete user data, breaking the hard D-011 gate. Pin it:
    # EXACTLY one $chk.Checked assignment, and it is  = $false . (?!=) excludes a
    # comparison; the  ($proceed -and $chk.Checked)  read carries no '=' and is skipped.
    text = read_text(UNINSTALL)
    assigns = re.findall(r"\$chk\.Checked\s*=(?!=)", text)
    assert len(assigns) == 1, \
        f"expected exactly one $chk.Checked assignment (the unchecked default), found {len(assigns)}"
    assert re.search(r"\$chk\.Checked\s*=\s*\$false", text), \
        "the checkbox's single assignment is not  = $false  -- it must default unchecked"


def test_uninstall_confirm_dialog_default_keep():
    # Z2 (#209): the confirm dialog must default to KEEP with no click-through to
    # deletion. OK is the AcceptButton and takes initial focus (Enter/click -> keep);
    # the checkbox starts unchecked and sits AFTER OK in the tab order. Any of the
    # plausible sabotages -- ActiveControl = $chk, a checked box, a checkbox TabIndex
    # ahead of OK -- opens a focus/tab path onto deletion and fails here.
    text = read_text(UNINSTALL)
    assert re.search(r"\$form\.AcceptButton\s*=\s*\$ok", text), \
        "OK is not the form AcceptButton (Enter would not map to the keep-default Remove)"
    assert re.search(r"\$form\.ActiveControl\s*=\s*\$ok", text), \
        "initial focus is not the OK button"
    assert not re.search(r"\$form\.ActiveControl\s*=\s*\$chk", text), \
        "initial focus is on the checkbox -- a click-through could check it"
    assert re.search(r"\$chk\.Checked\s*=\s*\$false", text), \
        "the delete checkbox does not start unchecked"
    m_ok = re.search(r"\$ok\.TabIndex\s*=\s*(\d+)", text)
    m_chk = re.search(r"\$chk\.TabIndex\s*=\s*(\d+)", text)
    assert m_ok and m_chk, "OK and/or checkbox TabIndex not set explicitly"
    assert int(m_chk.group(1)) > int(m_ok.group(1)), \
        f"checkbox TabIndex ({m_chk.group(1)}) is not after OK ({m_ok.group(1)}) -- tab could land on delete first"


def test_uninstall_confirm_dialog_single_guarded_call():
    # Z3 (#209): exactly ONE call site for Show-ConfirmDialog, and it is under a
    # -not $Silent guard. A second, unguarded call would let the silent lane build
    # the delete checkbox. (The '-Dir' arg distinguishes the call from the function
    # definition and the explanatory comment.)
    text = read_text(UNINSTALL)
    calls = re.findall(r"Show-ConfirmDialog\s+-Dir", text)
    assert len(calls) == 1, f"expected exactly one Show-ConfirmDialog call, found {len(calls)}"
    idx = text.index("Show-ConfirmDialog -Dir")
    guard_idx = text.rindex("if (", 0, idx)
    assert "-not $Silent" in text[guard_idx:idx], \
        "the Show-ConfirmDialog call is not guarded by -not $Silent"


def test_uninstall_fingerprint_guard():
    # FUND 2 (#209): the uninstaller checks that its target dir looks like a
    # Thoughtborne install BEFORE any deletion (thoughtborne.py, or a pyproject.toml
    # naming thoughtborne -- the same fingerprint setup.ps1 uses), so the ad-hoc
    # "copied elsewhere and run there" lane can never empty a stray folder. The guard
    # must sit ahead of the file-removal step in phase 2.
    text = read_text(UNINSTALL)
    assert "Test-IsThoughtborneDir" in text, "no install-dir fingerprint guard (Test-IsThoughtborneDir)"
    assert "thoughtborne.py" in text, "fingerprint guard: no thoughtborne.py check"
    guard_idx = text.index("if (-not (Test-IsThoughtborneDir")
    remove_idx = text.index("Remove-InstallTree -Dir $InstallDir")
    assert guard_idx < remove_idx, \
        "the fingerprint guard does not run before the install-tree removal"


def test_uninstall_registry_key_gated_on_remnants():
    # FIX 2 (#209): the registry-last property is actually delivered -- the Apps-list
    # key is dropped ONLY when no app remnants survive (a locked leftover keeps the
    # entry so Uninstall can be re-run). The RegPath removal must sit under a
    # no-remnants guard that reuses Test-KeepMatch, never touching files/user data.
    text = read_text(UNINSTALL)
    assert "$appRemnants" in text, "no app-remnants check gating the registry removal"
    m = re.search(r"if\s*\(\s*-not\s+\$appRemnants\s*\)\s*\{[^}]*Remove-Item\s+-LiteralPath\s+\$RegPath",
                  text, re.S)
    assert m, "the $RegPath removal is not gated on (-not $appRemnants)"
    # the remnant scan reuses the keep-list predicate (kept user data must not keep
    # the entry alive) and is driven by the effective delete decision.
    remnant_region = text[text.index("$userDataRemoved ="):text.index("if (-not $appRemnants)")]
    assert "Test-KeepMatch" in remnant_region, \
        "the remnant scan does not reuse Test-KeepMatch -- kept user data could wrongly count as a remnant"
    assert re.search(r"\(\s*-not\s+\$Silent\s*\)\s*-and\s+\$deleteUserData", remnant_region), \
        "the remnant scan's delete-mode is not the effective (-not $Silent)-and-checkbox decision"
    # #244: the SAME $appRemnants that gates the key removal reaches the closing
    # dialog, so the kept entry and what the notice says can never disagree.
    call_lns = [ln for ln in ps_code_lines(UNINSTALL) if "Show-DoneNotice -Dir" in ln]
    assert len(call_lns) == 1, \
        f"expected exactly one Show-DoneNotice call, found {len(call_lns)}"
    assert "-Remnants:$appRemnants" in call_lns[0], \
        "Show-DoneNotice is not fed the remnants verdict (-Remnants:$appRemnants)"
    assert "-DataKept:" in call_lns[0], \
        "Show-DoneNotice lost its -DataKept argument on the same call"


def test_uninstall_done_notice_reports_remnants():
    # #244: the closing dialog is honest about a partial removal. Show-DoneNotice takes
    # -Remnants, its remnants branch comes FIRST (the bad news wins over the data-kept
    # message), names the folder, says the Apps-list entry was kept on purpose, and
    # advises the hand-fix -- never a second run, which the phase-2 fingerprint guard
    # can refuse. The DataKept+Remnants overlap warns against deleting the whole
    # folder, where the kept recordings and key live. Read off the comment-stripped
    # code, so the prose of the branch's own comments can neither satisfy nor break it.
    code = "\n".join(ps_code_lines(UNINSTALL))
    start = code.index("function Show-DoneNotice")
    end = code.index("function ", start + 1)
    fn = code[start:end]
    m = re.search(r"param\(([^)]*)\)", fn)
    assert m, "Show-DoneNotice has no param block"
    for p in (r"\[string\]\s*\$Dir", r"\[switch\]\s*\$DataKept", r"\[switch\]\s*\$Remnants"):
        assert re.search(p, m.group(1)), f"Show-DoneNotice param block lacks {p}"
    assert re.search(r"if\s*\(\s*\$Remnants\s*\)", fn), "no remnants branch"
    assert re.search(r"elseif\s*\(\s*\$DataKept\s*\)", fn), "no data-kept branch"
    assert re.search(r"\}\s*else\s*\{", fn), "no plain-success branch"
    rm = re.search(r"if\s*\(\s*\$Remnants\s*\)\s*\{(.*?)\n\s*\}\s*elseif", fn, re.S)
    assert rm, "cannot isolate the remnants branch (it must come before the elseif)"
    rbody = rm.group(1)
    assert "$Dir" in rbody, "the remnants branch does not name the folder"
    assert "could not be removed" in rbody, "the branch does not say files survived"
    assert "Installed apps" in rbody and "kept" in rbody, \
        "the branch does not say the Apps-list entry was kept on purpose"
    assert "by hand" in rbody, "the branch gives no hand-fix advice"
    assert not re.search(r"\buninstall\b[^.]*\bagain\b", rbody, re.I), \
        "the remnants branch advises a re-run -- the fingerprint guard can refuse one"
    assert re.search(r"if\s*\(\s*\$DataKept\s*\)", rbody), \
        "the remnants branch does not handle kept data (whole-folder deletion would eat it)"


def test_uninstall_final_removedir_not_recursive():
    # FUND 1 (#209): the final "remove the now-empty install dir" must be
    # NON-recursive, so a misread of a populated dir as empty (an ACL/enum error)
    # cannot take kept data with it. The per-entry removal keeps -Recurse (it removes
    # whole subtrees like history/ in the delete variant) -- only the $Dir self-remove
    # is disarmed.
    text = read_text(UNINSTALL)
    assert re.search(r"Remove-Item\s+-LiteralPath\s+\$Dir\s+-Force", text), \
        "the final install-dir removal is not the non-recursive Remove-Item -LiteralPath $Dir -Force"
    # Order-independent: match -Recurse anywhere on the $Dir self-remove line, so a
    # ` -Force -Recurse ` swap can't slip a recursive weapon past a fixed-order regex.
    # ($Dir\b excludes $_.FullName / $RegPath / $InstallDir, whose lines may carry it.)
    assert not re.search(r"Remove-Item\s+-LiteralPath\s+\$Dir\b[^\n]*-Recurse", text), \
        "the final install-dir removal carries -Recurse (any flag order) -- a falsely-empty read could delete kept data"


def test_reinstall_accepts_denylist_residue():
    # FIX 1 (#209): after a keep-data uninstall the install dir holds ONLY denylist
    # residue (.env, history/, ...) with the fingerprint files gone. setup.ps1's
    # step-2 guard must not refuse that -- a dir whose EVERY entry matches the data
    # denylist is a re-installable Thoughtborne residue, so the install proceeds.
    # Assert the residue escape hatch lives inside step 2, reuses Test-DenylistMatch
    # over the existing entries, and still keeps the refuse path for a foreign file.
    text = read_text("setup.ps1")
    m = re.search(r"# 2\) Fingerprint.*?# 3\) Running", text, re.S)
    assert m, "could not isolate setup.ps1 step 2 (the fingerprint/refuse guard)"
    step2 = m.group(0)
    assert "Test-DenylistMatch" in step2, \
        "step 2 does not reuse Test-DenylistMatch for the denylist-residue check (FIX 1)"
    assert re.search(r"foreach\s*\(\s*\$\w+\s+in\s+\$existing\s*\)", step2), \
        "step 2 does not iterate $existing to classify the residue"
    assert re.search(r"if\s*\(\s*\(\s*-not\s+\$isThoughtborne\s*\)\s*-and\s+\(\s*-not\s+\$isDataResidue\s*\)\s*\)", step2), \
        "the refuse is not gated on (-not fingerprint) AND (-not residue) -- residue would still be refused or the guard weakened"
    assert "refusing to install" in step2, "step 2 lost its refuse path for a genuinely foreign folder"


def test_reinstall_residue_keeps_installwasfresh_false():
    # FIX 1 safety invariant (#209), the load-bearing half of the residue escape hatch.
    # $installWasFresh gates step 5's abort cleanup, which WIPES a partial fresh install
    # on a mid-copy failure. On a keep-data reinstall the dir holds real user-data
    # residue (.env, history/), so it MUST NOT count as fresh -- else an aborted copy
    # would delete that residue. It is initialized $true unconditionally, then set
    # $false the moment the dir is found non-empty (residue included); the residue
    # branch must never flip it back. Verified data-destroying mutation:
    # inserting  if ($isDataResidue) { $installWasFresh = $true }  passes every other
    # case -- so pin it here.
    text = read_text("setup.ps1")
    # Exactly one  $installWasFresh = $true  in the whole file (the init). (?!=) guards
    # against a hypothetical comparison (PowerShell has no ==, so belt-and-suspenders).
    true_assigns = re.findall(r"\$installWasFresh\s*=(?!=)\s*\$true", text)
    assert len(true_assigns) == 1, \
        f"expected exactly one  $installWasFresh = $true  (the unconditional init), found {len(true_assigns)}"
    # ...and it precedes the non-empty branch, so the init cannot be the one inside it.
    init_idx = text.index("$installWasFresh = $true")
    branch_idx = text.index("if ($existing.Count -gt 0)")
    assert init_idx < branch_idx, \
        "the  $installWasFresh = $true  init does not precede the non-empty branch"
    # Inside the non-empty branch (where residue is classified) it is only set $false.
    # Isolate step 2 so a later step's use of the variable can't mask a stray $true.
    m = re.search(r"# 2\) Fingerprint.*?# 3\) Running", text, re.S)
    assert m, "could not isolate setup.ps1 step 2 (the fingerprint/refuse guard)"
    branch = m.group(0)[m.group(0).index("if ($existing.Count -gt 0)"):]
    assert "$installWasFresh = $false" in branch, \
        "the non-empty branch does not mark the install non-fresh ($installWasFresh = $false)"
    assert "$installWasFresh = $true" not in branch, \
        "the non-empty/residue branch sets $installWasFresh back to $true -- the step-5 abort cleanup could then wipe kept user-data residue"


CASES = [
    test_ascii_only_no_bom,
    test_no_ungated_exit,
    test_denylist_covers_user_data,
    test_fingerprint_refusal_present,
    test_running_instance_guard_present,
    test_install_dir_resolution,
    test_registered_folder_key_is_shared,
    test_dryrun_present,
    test_local_zip_lane_has_no_download_fallback,
    test_shortcuts,
    test_handoff_starts_tool,
    test_no_secret_collection,
    test_launcher_astral_fallback,
    test_zip_lane_guard,
    test_setup_bat_wrapper,
    test_setup_bat_error_handling,
    test_setup_ps1_bat_lane_exit_signal,
    test_inplace_wrapper_protected,
    test_gitignore_covers_sandbox_secrets,
    test_wsb_template_portable,
    test_wsb_networking_default,
    test_wsb_logoncommand_waits_for_mount,
    test_wsb_well_formed_xml,
    test_sandbox_scripts_ascii,
    test_sandbox_launcher_present_and_safe,
    test_verify_threads_version,
    test_launcher_local_refuses_other_states,
    test_verify_local_installs_dev_build,
    test_wsb_clipboard_disabled,
    test_verify_injection_is_compiler_free,
    test_verify_notepad_is_optional,
    test_verify_reports_injection_route,
    test_verify_settings_lane_present,
    test_settings_checklist_present,
    test_launcher_boot_probe,
    test_launcher_cleanup_scoped,
    test_sandbox_files_cite_no_source_lines,
    test_verify_needles_match_the_tool,
    test_verify_settings_visible_needle,
    test_uninstall_ascii_only_no_bom,
    test_registry_write_present,
    test_registry_quiet_lane_silent,
    test_registry_write_dryrun_gated,
    test_setup_shortcut_and_registry_failures_wrapped,
    test_setup_registry_cmdlets_error_action_stop,
    test_displayversion_from_pyproject,
    test_displayicon_real_path,
    test_uninstall_keeplist_covers_user_data_excludes_venv,
    test_uninstall_removes_registry_key,
    test_uninstall_removes_shortcuts,
    test_uninstall_running_guard,
    test_uninstall_self_copy_temp,
    test_uninstall_console_hidden,
    test_uninstall_leaves_uv_untouched,
    test_uninstall_silent_keeps_data,
    test_uninstall_delete_flag_assignment_exclusivity,
    test_uninstall_checkbox_checked_assignment_exclusivity,
    test_uninstall_confirm_dialog_default_keep,
    test_uninstall_confirm_dialog_single_guarded_call,
    test_uninstall_fingerprint_guard,
    test_uninstall_registry_key_gated_on_remnants,
    test_uninstall_done_notice_reports_remnants,
    test_uninstall_final_removedir_not_recursive,
    test_reinstall_accepts_denylist_residue,
    test_reinstall_residue_keeps_installwasfresh_false,
]


def main():
    if SHOW:
        text = read_text("setup.ps1")
        m = re.search(r"#\s*DENYLIST-BEGIN(.*?)#\s*DENYLIST-END", text, re.S)
        globs = re.findall(r"'([^']+)'", m.group(1)) if m else []
        print("denylist globs:", ", ".join(globs))
        print("shortcuts:", ", ".join(re.findall(r"Name\s*=\s*'([^']+)'", text)[:2]))
        print()

    failures = []
    for case in CASES:
        try:
            case()
            print(f"PASS  {case.__name__}")
        except AssertionError as e:
            failures.append((case.__name__, str(e)))
            print(f"FAIL  {case.__name__}: {e}")
        except Exception as e:  # a crash is also a failure
            failures.append((case.__name__, f"{type(e).__name__}: {e}"))
            print(f"ERROR {case.__name__}: {type(e).__name__}: {e}")

    if failures:
        print(f"\nFAIL: {len(failures)}/{len(CASES)} case(s) failed")
        return 1
    print(f"\nOK: all {len(CASES)} setup-mechanics cases pass")
    return 0


def test_all():
    """The pytest entry point (#242): the whole driver as one collected test."""
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
