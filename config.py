"""
Configuration Module for Thoughtborne

This module contains all configuration constants and settings.
It reads the install directory's .env and personal_settings.json and
provides default values.
It also owns the legacy archive-layout migration (#50), kept next to the
path constants it serves.
"""

import copy
import difflib
import json
import logging
import re
from datetime import datetime
from pathlib import Path

# Pure, ctypes-free hotkey lexical layer (#55): shared with hotkey_manager so a
# config-time override is validated by the exact logic that registers it at
# runtime. hotkey_parse imports nothing Windows-bound, so config stays importable
# off-Windows (the test drivers depend on that).
from hotkey_parse import (
    parse_hotkey_lexical, canonical_combo, classify_key, combo_rejection_reason,
    HotkeyParseError, KEY_INVALID,
)

# Import-time warnings, collected instead of logged (#206): at `import config` no
# log handler exists yet, so a direct log call falls to logging.lastResort (stderr)
# and never reaches thoughtborne.log -- which is where the README promises it. Every
# import-time lane appends plain strings here; main() replays them through
# replay_import_warnings() once the handlers exist, the same after-the-fact pattern
# migrate_legacy_archives() uses.
IMPORT_WARNINGS = []

_config_logger = logging.getLogger('Thoughtborne.Config')


def replay_import_warnings() -> list:
    """Log every import-time warning again, now that log handlers exist (#206).

    Called once from main(), beside the migrate_legacy_archives() replay. Returns
    the list so a test driver can assert on what was replayed.
    """
    for _msg in IMPORT_WARNINGS:
        _config_logger.warning(_msg)
    return IMPORT_WARNINGS

# ===== PATHS =====
SCRIPT_DIR = Path(__file__).parent.absolute()

# ===== VERSION: the one string, read from pyproject.toml (#268, #281) =====
# pyproject.toml carries the repo's only version string (RELEASING.md) and ships
# beside the script on every install path -- the release ZIP lists it under must_have
# (build-release-zip.sh), a clone has it anyway, and an in-place update overwrites it
# with the new release's copy (D-013), so the shown version always moves with the
# files. Read with the SAME line-anchored regex setup.ps1 uses for the Installed-apps
# DisplayVersion (its Get-InstalledVersion): the two answer one question about one
# file, so the patterns are kept identical. tomllib is deliberately not used -- a second
# way of reading the file could drift from setup.ps1's.
_VERSION_RE = re.compile(r'(?m)^\s*version\s*=\s*"([^"]+)"')


def read_version(path=None):
    """The installed version from pyproject.toml, or None when it cannot be read.

    Fail-open like every other reader here: missing, unreadable, undecodable or
    unparseable all yield None, and each surface then shows nothing rather than a
    guess -- a version display must never cost a start. An empty value collapses to
    None too, so "no version" has exactly one shape. Never raises, and never adds to
    IMPORT_WARNINGS: a missing version is cosmetic, not a configuration problem, and
    a log line about a file the user never edits would be noise.

    `path` exists for the tests; production reads SCRIPT_DIR / "pyproject.toml".
    """
    p = Path(path) if path is not None else SCRIPT_DIR / "pyproject.toml"
    try:
        # utf-8-sig for the same reason .env is read that way: a BOM must not cost
        # the value. UnicodeDecodeError is a ValueError, not an OSError, so it needs
        # naming here or the fail-open has a hole.
        text = p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    m = _VERSION_RE.search(text)
    if not m:
        return None
    return m.group(1).strip() or None


VERSION = read_version()

# ===== CHECKOUT STATE: the commit a clone is running (#297) =====
# The version above only moves on a release commit (RELEASING.md), which is exact
# for an installed copy -- an immutable release snapshot -- and stale in a checkout,
# where the code keeps moving under the last released number. So a checkout names
# the commit it points at as well. The gate is the `.git` beside the script, which
# separates the two delivery paths exactly rather than by guesswork: an install
# comes out of `git archive` and build-release-zip.sh asserts no `.git` reaches the
# ZIP. Read with the standard library alone -- a `git` subprocess at startup is not
# worth the seconds it can cost on a cold Windows box, and the known limit that
# comes with it is named here: the id says which commit the checkout points at, not
# whether files were edited since. A dirty marker would need a real `git status`.
# Only the `.git` NEXT TO the script is read, never one in a parent directory --
# #238's lesson, where an install nested in another code tree inherited that tree's
# state. Fail-open like read_version(): any problem yields no suffix, never an
# exception, and never an IMPORT_WARNINGS entry -- this display is cosmetic.
_GIT_SHA_LEN = 7
_HEX = set("0123456789abcdef")


def _git_dir(script_dir):
    """The repository directory beside `script_dir`, or None."""
    g = Path(script_dir) / ".git"
    if g.is_file():                     # worktree/submodule: a "gitdir: <path>" line
        text = g.read_text(encoding="utf-8").strip()
        if not text.startswith("gitdir:"):
            return None
        g = Path(text.split(":", 1)[1].strip())
        if not g.is_absolute():
            g = Path(script_dir) / g
    return g if g.is_dir() else None


def _head_commit(git_dir):
    """The short commit HEAD resolves to: a loose ref, packed-refs, or a detached
    HEAD carrying the sha itself."""
    head = (git_dir / "HEAD").read_text(encoding="utf-8").strip()
    if head.startswith("ref:"):
        ref = head.split(":", 1)[1].strip()
        if not ref.startswith("refs/") or ".." in ref:   # git writes refs/... only
            return None
        loose = git_dir / ref
        if loose.is_file():
            sha = loose.read_text(encoding="utf-8").strip()
        else:
            sha = None
            packed = git_dir / "packed-refs"
            if packed.is_file():
                for line in packed.read_text(encoding="utf-8").splitlines():
                    if line[:1] in ("#", "^") or not line.strip():
                        continue
                    parts = line.split(None, 1)
                    if len(parts) == 2 and parts[1].strip() == ref:
                        sha = parts[0].strip()
                        break
            if sha is None:
                return None
    else:
        sha = head
    sha = sha.lower()               # one spelling, validated and shown
    if len(sha) < _GIT_SHA_LEN or any(c not in _HEX for c in sha):
        return None
    return sha[:_GIT_SHA_LEN]


def _head_moved(git_dir):
    """When this working copy last moved, from the reflog's final entry
    (`<old> <new> <name> <mail> <unix-ts> <tz>\\t<action>`).

    The reflog is plain text in every clone, where the commit's own date sits in a
    packfile that reading would mean reimplementing. It answers the question a
    checkout following the release pointer actually has -- "when did my launcher
    last pull" -- not when the code was written. Formatted in the reader's local
    time zone rather than the offset written beside it (the same machine, either way).
    """
    p = git_dir / "logs" / "HEAD"
    if not p.is_file():
        return None
    with p.open("rb") as f:                     # only the last line matters
        try:
            f.seek(-4096, 2)
        except OSError:
            f.seek(0)
        tail = f.read().decode("utf-8", "replace")
    lines = [ln for ln in tail.splitlines() if ln.strip()]
    if not lines:
        return None
    left = lines[-1].split("\t", 1)[0].split()
    if len(left) < 2 or not left[-2].isdigit():
        return None
    ts = int(left[-2])
    if not 0 < ts < 4102444800:                 # up to 2100, against junk
        return None
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M")


def read_checkout_state(script_dir=None):
    """(short commit, "YYYY-MM-DD HH:MM" of the last HEAD move) -- each None on any
    problem, and (None, None) where there is no `.git` at all. Never raises.

    `script_dir` exists for the tests; production reads SCRIPT_DIR.
    """
    _failed = (OSError, UnicodeDecodeError, ValueError, IndexError)
    try:
        g = _git_dir(SCRIPT_DIR if script_dir is None else script_dir)
        if g is None:
            return None, None
        try:
            sha = _head_commit(g)
        except _failed:
            sha = None
        try:
            moved = _head_moved(g)
        except _failed:
            moved = None
        return sha, moved
    except _failed:
        return None, None


CHECKOUT_COMMIT, CHECKOUT_MOVED = read_checkout_state()

# Two forms of one fact, split by who reads them (#297): the masthead is a glance
# surface with a hard budget -- the columns the tagline leaves -- so it carries the
# version and the id and nothing more; the log line has no budget and is where a
# bug report looks, so the timestamp lives only there. "unknown" stays here rather
# than at the log call, so a version that could not be read has one shape even when
# a commit id exists beside it.
VERSION_DISPLAY = None if not VERSION else (
    f"v{VERSION}+{CHECKOUT_COMMIT}" if CHECKOUT_COMMIT else f"v{VERSION}")
VERSION_LOG = (VERSION or "unknown") + (
    "" if not CHECKOUT_COMMIT else " (checkout {}{})".format(
        CHECKOUT_COMMIT, f", last moved {CHECKOUT_MOVED}" if CHECKOUT_MOVED else ""))

# ===== .env: the ONE key source (#238, #269 / D-017) =====
# Thoughtborne's API keys come from the .env in its install directory and from
# nowhere else -- not from a Windows or shell variable of the same name, and nothing
# from this file is put into the process environment (D-017). The two halves of the
# product used to parse this file with two different parsers (a third-party loader
# here, a stdlib reader in the settings app), which disagreed on quoted values,
# `export` lines and comment tails. That loader also resolved a ${VAR} in a value out
# of the very environment D-017 rules out, and it merged the file into os.environ
# without overriding a name already there -- so a tool relaunched by the settings app
# inherited the previous instance's values and kept using the key they carried
# instead of the one just written to this file, with nothing on screen saying so.
# read_env_file is now the only parser -- settings_io.read_env is a thin call into it
# -- so the settings window can never show a key the tool does not use, or hide one
# it does (the parity D-002 needs, here true by construction).
# The path is explicit (#238): the old loader, called without one, searched UPWARD
# from this file (from the cwd under a debugger, a REPL or a `-c` start), so a
# keyless install nested in another code tree inherited an ancestor's .env that no
# repair surface shows. utf-8-sig because PowerShell 5.1 writes a BOM with `-Encoding UTF8`, and a
# BOM read as plain utf-8 glues itself to the FIRST key name -- the console then
# reports "no key" while the settings window shows the key just entered there.
# A `#` that starts the value or follows whitespace begins a comment; one with a
# non-whitespace neighbour on its left belongs to the value (`abc#def`).
_ENV_COMMENT_RE = re.compile(r"(^|\s)#")
# The writer's side of the same grammar (#328): a value carrying whitespace or a `#`
# is spelled in quotes rather than bare -- see format_env_value below, which is this
# parser's inverse and lives beside it so the two cannot drift apart.
_ENV_NEEDS_QUOTES = re.compile(r"\s|#")


def read_env_file(path, *, encoding="utf-8-sig") -> tuple:
    """Parse a `.env` into ({KEY: value}, [warning, ...]). Never raises.

    The single .env parser for the whole product (D-017): config derives the two API
    keys and the D-004 opt-out from it at import, and settings_io.read_env calls it
    for the settings app. The rules, written out for users in .env.example's header:
    uncommented lines only; an optional leading `export ` is dropped; the split is at
    the first `=`, key and value whitespace-stripped; a value in one pair of matching
    quotes is taken literally between them (anything after the closing quote is
    ignored), while a lone quote character with no partner on the line is no quoting
    at all -- it stays part of the value, and a warning says so (#328); an unquoted
    value loses a `#` comment that starts it or follows whitespace; `${VAR}` is NOT
    expanded; a duplicate key is last-wins; a blank value
    counts as no key at all and is left OUT of the dict -- so "no key" has exactly one
    shape and no caller can invent a distinction between missing and empty. A value is
    therefore never None either, which settings_io.env_has_key relies on (it calls
    .strip() on what it gets, and a None there would crash the settings window's
    first-run decision).

    `encoding` is keyword-only so the static guard's pinned `encoding="utf-8-sig"`
    cannot drift into a positional argument.

    Warnings are returned rather than logged: at import time no log handler exists
    yet (#206), so config appends them to IMPORT_WARNINGS for main() to replay, while
    settings_io drops them (its GUI shows empty fields instead). An absent file is
    silent -- keyless is a supported state -- while every other failure degrades to a
    warning and no keys, never a traceback before logging exists.
    """
    values = {}
    warnings = []
    try:
        raw = Path(path).read_bytes()
    except FileNotFoundError:
        return values, warnings
    except Exception as e:
        # Broad on purpose: a locked file raises OSError and a directory in its place
        # IsADirectoryError, and either used to abort the import -- taking the
        # settings app that would repair the file down with it.
        warnings.append(f"Could not load {path} ({type(e).__name__}: {e}); "
                        f"continuing without API keys")
        return values, warnings
    if raw[:3] == b"\xef\xbb\xbf":
        warnings.append(f"{path} starts with a UTF-8 byte-order mark (BOM); tolerated")
    try:
        text = raw.decode(encoding)
    except Exception as e:
        # An ANSI/cp1252 or UTF-16 save: UnicodeDecodeError is a ValueError, not an
        # OSError, so it needs its own lane here.
        warnings.append(f"Could not load {path} ({type(e).__name__}: {e}); "
                        f"continuing without API keys")
        return values, warnings
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith(("export ", "export\t")):
            s = s[len("export"):].lstrip()
        key, sep, rest = s.partition("=")
        key = key.strip()
        if not sep or not key:
            continue
        value = rest.strip()
        quote = value[:1]
        if quote in ("'", '"') and value.find(quote, 1) != -1:
            # Quoted: literal between the quotes, the rest of the line ignored. This
            # is why the comment rule is an ELSE rather than a later step -- a `#`
            # inside quotes belongs to the value.
            value = value[1:value.find(quote, 1)]
        else:
            if quote in ("'", '"'):
                # An opening quote with no partner (`KEY="abc`). The value keeps the
                # character -- changing that would change what a running tool reads
                # out of files that exist today -- but it no longer does so in silence
                # (#328). The key NAME is safe to print, the value never is.
                warnings.append(f"{path}: unterminated quote in the value of {key}; "
                                f"the quote character is kept as part of the value")
            cut = _ENV_COMMENT_RE.search(value)
            value = (value[:cut.start()] if cut else value).strip()
        if value:
            values[key] = value       # last line wins ...
        else:
            values.pop(key, None)     # ... and a later blank line clears an earlier
                                      # value, so the LAST line always decides
    return values, warnings


def format_env_value(value: str) -> str:
    """Spell `value` for the right-hand side of a `KEY=...` line so that the parser
    above reads it back unchanged (#328) -- its inverse, living beside it because the
    two are one grammar: a change to the reading rules is a change here, on the same
    screen. `settings_io.write_env`, the only writer of `.env` (D-002), is the caller.

    `value` arrives cleaned the way that writer cleans one: a single line, stripped
    (settings_io._clean_env_updates). Edge whitespace is therefore ruled out before
    this function, not by it -- the quoted spelling would carry it back exactly, since
    the parser strips the line and the raw right-hand side but never inside a pair of
    quotes.

    Bare wherever bare reads back both EXACTLY and SILENTLY, so a normal API key's
    line stays byte-identical to what it always was. Quoted -- in one pair of a quote
    character the value does not itself contain, which the parser then takes literally
    between them -- when the value carries whitespace or a `#`, or opens with a quote
    character: the `#` and the leading quote are the real misreads (a comment cut, the
    quoted lane), while inner whitespace is quoted on top of them so an
    `export KEY=...` line stays shell-sourceable (D-002: change the value, not the
    line's form).

    Raises ValueError for the values no spelling of this grammar carries: they hold
    BOTH quote characters -- so no pair is free to enclose them -- together with a
    leading quote or a `#` the comment rule would cut at, either of which rules bare
    out too. A leading quote rules it out in both its shapes: with a partner further
    in, the parser's quoted lane cuts the value; without one the value does come back
    whole, but the reader warns about an unterminated quote at every start -- over a
    line this writer produced, which is the one thing it may not leave behind. The
    message names the problem and never echoes the value (it travels into the settings
    app's save-failure dialog) -- a loud refusal beats the silently truncated key this
    function exists to rule out."""
    leads_quote = value[:1] in ("'", '"')
    if not _ENV_NEEDS_QUOTES.search(value) and not leads_quote:
        return value
    for quote in ('"', "'"):
        if quote not in value:
            return quote + value + quote
    # Both quote characters are in the value, so neither can enclose it. Bare is the
    # last resort, and only where the parser hands the line back exactly AND without
    # a warning -- which rules out a leading quote either way (cut by the quoted lane,
    # or warned about as unterminated) and a `#` the comment rule would cut at.
    if not leads_quote and _ENV_COMMENT_RE.search(value) is None:
        return value
    raise ValueError("a value that holds both quote characters together with a '#' "
                     "or a leading quote cannot be stored in .env unambiguously -- "
                     "remove one of them and save again")


_ENV_VALUES, _env_warnings = read_env_file(SCRIPT_DIR / ".env", encoding="utf-8-sig")
IMPORT_WARNINGS.extend(_env_warnings)

# ===== .env-borne settings (#166 / D-004, route confirmed by D-017) =====
# The developer opt-out for a second instance. It lives in .env like the keys and is
# read by the same parser -- a shell or system variable of this name is NOT consulted
# (D-017). Same truthiness as before: any non-blank value except 0 / false / no turns
# the guard off.
_optout = (_ENV_VALUES.get("THOUGHTBORNE_ALLOW_SECOND_INSTANCE") or "").strip().lower()
ALLOW_SECOND_INSTANCE = bool(_optout) and _optout not in ("0", "false", "no")

LOG_FILE = SCRIPT_DIR / "thoughtborne.log"
# Unified history layout (#50): one folder to open, audio and transcripts as
# timestamp-paired siblings. Pre-#50 layouts (voice_archive/ + text_archive/)
# are migrated by migrate_legacy_archives() below.
HISTORY_FOLDER = SCRIPT_DIR / "history"
ARCHIVE_FOLDER = HISTORY_FOLDER / "audio"
TEXT_ARCHIVE_FOLDER = HISTORY_FOLDER / "transcripts"


def migrate_legacy_archives(base_dir=None) -> list:
    """Move the pre-#50 archive folders into the unified history/ layout (#50).

    voice_archive/ -> history/audio/ and text_archive/ -> history/transcripts/,
    each pair handled independently, via an atomic same-volume directory rename
    (no copying -- years of recordings move as one metadata operation, and the
    #49 .partial sidecars travel along, so the startup recovery finds them at
    the new location).

    MUST run before anything creates or scans the new folders: before
    AudioRecorder / transcriber construction (their mkdir calls) and before
    recover_partial_files(). main() calls it first thing.

    Never deletes user data, and never raises -- any failure degrades to a
    WARNING and leaves the old folder untouched for the next start. The only
    thing it ever removes is a truly EMPTY new-side folder (rmdir), which is
    what heals the "migration failed once, mkdir then created empty new
    folders" state.

    base_dir parameterizes the layout root for tests; production uses
    SCRIPT_DIR. Returns the list of user-facing event strings (also logged
    here) so a test driver can assert on outcomes.
    """
    base = base_dir if base_dir is not None else SCRIPT_DIR
    pairs = [
        (base / "voice_archive", base / "history" / "audio"),
        (base / "text_archive", base / "history" / "transcripts"),
    ]
    events = []
    for old, new in pairs:
        try:
            if not old.is_dir():
                continue  # nothing legacy here: fresh start or already migrated
            if new.is_dir():
                try:
                    # Only succeeds on a truly empty directory -- inherently
                    # safe. Heals the failed-first-attempt state where a later
                    # mkdir created the new folder empty.
                    new.rmdir()
                except OSError:
                    msg = (f"Old and new archive folders BOTH exist -- touching "
                           f"neither. Old: {old}  New: {new}  To resolve: move "
                           f"the files from the old folder into the new one "
                           f"while Thoughtborne is not running, then delete the "
                           f"emptied old folder.")
                    _config_logger.warning(msg)
                    events.append(msg)
                    continue
            new.parent.mkdir(parents=True, exist_ok=True)
            n_files = sum(1 for f in old.rglob("*") if f.is_file())
            old.rename(new)  # os.rename underneath: atomic on the same volume
            msg = (f"Archive migrated to the new layout: {old.name} -> "
                   f"{new.relative_to(base)} ({n_files} files)")
            _config_logger.info(msg)
            events.append(msg)
        except OSError as e:
            if not old.exists() and new.is_dir():
                # Benign race: a second instance migrated this pair first.
                _config_logger.info(f"{old.name} was already migrated by another instance")
                continue
            msg = (f"Could not migrate {old} -> {new} ({e}). Your files are "
                   f"untouched in {old}; the next start retries the migration "
                   f"(or explains how to resolve it).")
            _config_logger.warning(msg)
            events.append(msg)
        except Exception as e:
            # A rescue/maintenance path must never block the start (#50).
            msg = (f"Unexpected error migrating {old} -> {new} ({e}). Your "
                   f"files are untouched in {old}; the next start retries the "
                   f"migration (or explains how to resolve it).")
            _config_logger.error(msg, exc_info=True)
            events.append(msg)
    return events

# ===== AUDIO SETTINGS =====
CHUNK = 1024
CHANNELS = 1
RATE = 16000

# ===== AUDIO PREPROCESSING =====
# Removes keyboard click sounds at end of recording and adds silence for better transcription
AUDIO_TRIM_END_MS = 300       # Milliseconds to trim from end (removes hotkey click sound)
AUDIO_SILENCE_PADDING_MS = 1000  # Milliseconds of silence to add at end (helps API detect end of speech)

# ===== CRASH-SAFETY SIDECAR (#49) =====
# During recording, an observer thread appends the captured audio to a raw-PCM
# .partial file in ARCHIVE_FOLDER every SIDECAR_FLUSH_SECONDS (flush + fsync per
# batch), so a hard kill / crash / BSOD loses at most this many seconds of
# dictation. Guide value, not gospel: smaller shrinks the loss window, larger
# reduces disk traffic. The write runs off the capture hot path either way.
SIDECAR_FLUSH_SECONDS = 5

# ===== AUDIO STALL / DEADLOCK GUARDS (#128) =====
# A stalled microphone (e.g. a Bluetooth headset that stops delivering audio, or
# a driver that wedges at OS level) must never freeze the app. The capture read
# no longer blocks unbounded inside the stream lock: record_chunk() polls
# get_read_available() every AUDIO_READ_POLL_SECONDS and only reads once a full
# CHUNK is ready (so the read returns at once); no full chunk for
# AUDIO_STALL_TIMEOUT_SECONDS is treated as device loss and routed into the #49
# endgame. No critical thread (the hotkey listener, the exit path) ever waits
# unbounded on that lock or runs a native audio close itself: _close_stream()
# acquires the lock with AUDIO_CLOSE_LOCK_TIMEOUT and runs stop_stream()/close()
# on a throwaway worker bounded by the SAME timeout as a join -- on either
# timeout it abandons (poisons) the wedged stream so hotkeys stay alive, and the
# next recording rebuilds the pipeline. Opening the device is likewise bounded by
# AUDIO_OPEN_TIMEOUT_SECONDS on a worker thread. All are guide values (stability
# is principle #1), not protocol constants.
AUDIO_READ_POLL_SECONDS     = 0.005   # ~5 ms between availability polls; << one 64 ms chunk, not a busy-spin
AUDIO_STALL_TIMEOUT_SECONDS = 5.0     # no full chunk this long => device loss; clears the ~0.5-1.0 s BT warm-up
AUDIO_CLOSE_LOCK_TIMEOUT    = 2.0     # cap for BOTH the close lock acquire and the close-worker join (worst case ~2+2 s, rare)
AUDIO_OPEN_TIMEOUT_SECONDS  = 8.0     # PyAudio init + stream open on a worker; generous for BT warm-up

# ===== MICROPHONE ALARM (#119, D-035) =====
# A dead microphone delivers a filler of one or two 16-bit steps, not exact zeros; at
# three the noise of a quiet room begins, so do not raise the peak without measuring.
# The lead-in is skipped because a headset may start with a click.
MIC_ALARM_ENABLED         = True                # personal_settings: sounds.microphone_alarm
MIC_ALARM_VOLUME          = 0.2                 # 0..1
MIC_ALARM_PITCH_HZ        = 660
SILENT_MIC_PEAK           = 2
SILENT_MIC_LEAD_IN_CHUNKS = 8                   # ~0.5 s
SILENT_MIC_CHUNKS         = 10 * RATE // CHUNK  # ~10 s

# ===== CHECK FOR A NEWER RELEASE (#136, D-037) =====
UPDATE_CHECK_ENABLED = True     # the default; personal_settings: updates.check

# Recording-loop liveness guard (#128): if get_read_available() itself wedges at
# driver level, the recording-loop thread stays is_alive() but pins _stream_lock
# forever inside record_chunk() and never captures another chunk. The recording
# loop stamps a monotonic tick every iteration; on the next Ctrl+Alt+W,
# on_start_recording treats a tick older than this as a wedged loop and refuses to
# start a recording that would look live but stay silent. Well above the worst-
# case legitimate iteration (~9 s: 5 s stall watchdog + 2+2 s bounded close), so a
# merely busy loop is never mistaken for a wedged one.
RECORDING_LOOP_STALE_SECONDS = 15.0

# ===== GROQ API SETTINGS =====
GROQ_MODEL = "whisper-large-v3-turbo"  # 'groq' carousel entry (fastest)
GROQ_LARGE_MODEL = "whisper-large-v3"  # 'groq-large' carousel entry (higher accuracy, #36)
# The Groq SDK's own default, spelled out because handing it CONNECT_TIMEOUT_SECONDS
# replaces its whole timeout.
GROQ_TIMEOUT_SECONDS = 60.0
MAX_PARALLEL_TRANSCRIPTIONS = 3

# ===== API SELECTION =====
# BUILTIN_DEFAULT_API is the shipped startup engine, kept pristine so the settings
# app (#144) can tell "user is on the default" from an explicit pick and write a
# defaults.api override only when it differs -- exactly like DEFAULT_HOTKEYS below.
# A personal_settings 'defaults.api' override reassigns DEFAULT_API (not this).
BUILTIN_DEFAULT_API = "elevenlabs"  # Standard API at startup (#343)
DEFAULT_API = BUILTIN_DEFAULT_API
# True once a valid personal_settings 'defaults.api' has been accepted below (#193,
# D-008): PRESENCE decides, not difference -- a hand-written "api" equal to the
# built-in default pins it deliberately and must outrank the remembered engine
# (engine_memory.py) exactly like any other explicit value.
DEFAULT_API_IS_EXPLICIT = False
AVAILABLE_APIS = ["elevenlabs", "soniox-live", "soniox", "groq-large", "groq"]  # Carousel order (Ctrl+Alt+L)
# Hotkey action -> the engine it selects (#355, D-038). Named after the engine, not after
# its place in the list, so a changed lineup never moves a key a user has learned.
ENGINE_ACTIONS = {f"select_engine_{api.replace('-', '_')}": api for api in AVAILABLE_APIS}

# ===== API DISPLAY (single source of truth, #30/#37) =====
# One label set for everything user-facing: the status block, the API lineup,
# and the transcribers' get_name(). Labels and descriptors match the README
# model-lineup wording (#47); if this wording ever changes, change README.md
# and README.de.md in the same commit (bilingual rule in AGENTS.md).
# With today's labels a descriptor fits in 29 characters at most: the masthead row of a
# pinned engine starts with its key and ends with " (default)". A longer one costs every
# engine list its descriptors (console_ui._model_zone; test_console_ui pins each engine).
# AVAILABLE_APIS above stays the only ordering source.
API_DISPLAY = {
    "elevenlabs":  {"label": "ElevenLabs Scribe v3", "descriptor": "excellent quality, fast"},
    "soniox-live": {"label": "Soniox Live v6", "descriptor": "very good quality, instant"},
    "soniox":      {"label": "Soniox v6",      "descriptor": "excellent quality, slower"},
    "groq-large":  {"label": "Groq Whisper Large v3", "descriptor": "good quality, fast, free"},
    "groq":        {"label": "Groq Whisper Turbo v3", "descriptor": "decent quality, fastest, free"},
}

# ===== API KEY ENV VARS (single source, #200) =====
# Which .env key backs each engine, so the key-aware console lineup can grey an
# engine whose key is absent without constructing it (construction is what fails
# on a keyless start). The five engines collapse onto three keys, matching the
# _get_*_key sites in transcriber.py. Keyed by AVAILABLE_APIS entries; the
# engine_has_key test guards that this map covers exactly that set.
API_KEY_ENV = {
    "elevenlabs":  "ELEVENLABS_API_KEY",
    "soniox-live": "SONIOX_API_KEY",
    "soniox":      "SONIOX_API_KEY",
    "groq-large":  "GROQ_API_KEY",
    "groq":        "GROQ_API_KEY",
}


def engine_has_key(api, env=None):
    """True when the .env key backing `api` is present and non-empty (#200).

    Pure and off-Windows-testable: `env` defaults to the values parsed from the
    install directory's `.env` at import (D-017 -- the process environment is not a
    key source); tests inject a {var: value} dict. An engine not in API_KEY_ENV ->
    False (defensive). Reads the same values config derives the *_API_KEY
    constants from, so the lineup can never disagree with what
    _create_startup_transcriber actually constructed. Presence only, matching
    MissingAPIKeyError's "not set" test -- a present-but-wrong key reads as
    having a key (the engine starts; the error surfaces at transcription time).
    """
    var = API_KEY_ENV.get(api)
    if not var:
        return False
    val = _ENV_VALUES.get(var) if env is None else env.get(var)
    return bool(val and val.strip())


# ===== ARCHIVE ENGINE TOKENS (single source, #84) =====
# Filename tokens naming the engine that produced an archived transcript/recording (#62).
# Keyed by a stable internal engine id (underscored, so it never collides with the hyphenated
# carousel/API keys in AVAILABLE_APIS). The token strings are the only thing that ever
# changes. Deliberately more technical than the in-tool #86 labels: the audience derives the
# engine from a filename, no legend. The Son… / GWhisper… stems stay recognizably consistent
# with the #86 labels (Soniox …, Groq Whisper …). The version suffix records the model
# generation the tool REQUESTED (the pin) -- `-v6` for the Live and async REST engines since
# the #342 re-pin (`-v5` from #121 before it) -- which stays truthful even if Soniox
# silently serves a newer generation under the old name (#82); a re-pin updates the token
# from that point on, and existing archive files keep the token they were written with.
ENGINE_TOKENS = {
    "soniox_live":  "SonLive-v6",     # Soniox Live (websocket RT)
    "soniox_async": "Son-v6",         # soniox slot, async REST
    "groq_large":   "GWhisperLar-v3", # Groq whisper-large-v3
    "groq_turbo":   "GWhisperTur-v3", # Groq whisper-large-v3-turbo
    "elevenlabs_scribe": "Scribe-v3", # ElevenLabs Scribe v3, file upload (#343)
    "unknown":      "unknown",        # defensive completeness (engine_code fall-through)
}

# ===== API KEYS =====
# From the install directory's .env only -- never the process environment (D-017).
# Trimmed: with a space at its edge the HTTP library refuses the key and quotes it in its
# error message, which is logged (D-036).
GROQ_API_KEY = _ENV_VALUES.get('GROQ_API_KEY', '').strip()
SONIOX_API_KEY = _ENV_VALUES.get('SONIOX_API_KEY', '').strip()
ELEVENLABS_API_KEY = _ENV_VALUES.get('ELEVENLABS_API_KEY', '').strip()

# ===== CONNECT LIMIT, ALL ENGINES (#352) =====
# How long an engine tries to connect before it reports "no connection". It counts per
# server address, and Python tries the addresses behind a name one after the other: on a
# dead line ElevenLabs (one address) gives up after 5 s, Soniox (two) after 10 s. Without
# a limit Windows takes 21 s per address (measured 2026-12-26), which also delayed runs
# whose second address answered at once. Not shorter, so a slow line still connects; a
# recording given up on stays retryable.
# Groq takes up to three times as long: its SDK repeats a failed attempt twice, left on
# because that also bridges a short overload.
# Soniox Live is stricter: websockets also counts the limit for the whole opening, so a
# dead first address uses it up and the text comes from the file engine.
CONNECT_TIMEOUT_SECONDS = 5.0

# ===== DICTATION LANGUAGES, ALL ENGINES (#8) =====
# German and English, with nothing to switch. Soniox takes the list as hints, which lean
# recognition towards these languages without ruling out others; ElevenLabs takes the
# first as the main language and the rest as further ones. Groq's Whisper accepts a single
# language, and with "de" it turned English speech into broken German, so its request
# names none and Whisper detects the language itself.
DICTATION_LANGUAGES = ["de", "en"]

# ===== ELEVENLABS SCRIBE SETTINGS (#343) =====
# File engine: one request uploads the recording and returns the finished transcript.
ELEVENLABS_API_BASE = "https://api.elevenlabs.io"
ELEVENLABS_MODEL = "scribe_v3"
# Smoothed transcript: Scribe drops fillers, false starts and repetitions. Measured on
# German dictation without loss of content; the price is a slightly more formal tone.
# Fixed on purpose, not a setting (#343).
ELEVENLABS_NO_VERBATIM = True
# After the upload the client waits for the whole job, so httpx's read limit is the
# one that binds (measured 2026-11-17: 5.4 s for 10 minutes of audio, 12.3 s for 33
# minutes -- httpx's own 5 s default would cut a 10-minute dictation off). Generous on
# purpose: running out costs the dictation and leaves a transcript at ElevenLabs whose
# id the tool never learns, while a hanging service only costs waiting -- the recording
# stays retryable. Connecting has its own, far shorter limit (CONNECT_TIMEOUT_SECONDS).
ELEVENLABS_TIMEOUT_SECONDS = 300.0
# ElevenLabs stores every transcript, and the engine deletes it again -- but not at
# once. A DELETE sent right after the response was answered with 200 and still left
# the transcript in place in most runs; from 0.5 s on it took effect in 27 of 27 runs,
# for 12 s, 3 min and 10 min of audio alike (measured 2026-11-17). So the delete runs
# after the text is returned, this long after the response, with room to spare.
ELEVENLABS_DELETE_DELAY_SECONDS = 2.0
# Limit per phase for that one delete call. Short, because a pending delete is allowed
# to hold up the end of the process (see ElevenLabsTranscriber._delete_transcript);
# measured deletes took 0.25-0.53 s.
ELEVENLABS_DELETE_TIMEOUT_SECONDS = 5.0

# ===== SONIOX ASYNC REST API SETTINGS =====
# Async REST engine: used by the 'soniox' slot for all recordings and as the
# empty-live fallback (#31, #212). File upload → transcription → polling →
# result.
SONIOX_ASYNC_API_BASE = "https://api.soniox.com"
SONIOX_ASYNC_MODEL = "stt-async-v6"
# The interval stays at 0.5 s on purpose (#342): polling at 0.25 s or 0.1 s gained
# nothing measurable, since the wait is Soniox's processing time, while Soniox
# rate-limits its async API per minute and its Node SDK polls no faster than 1 s.
SONIOX_ASYNC_POLL_INTERVAL = 0.5   # Seconds of pause after each poll, not the poll period
SONIOX_ASYNC_MAX_POLL_ATTEMPTS = 600  # x (interval + one poll round trip): roughly 6-7 minutes
# Limit per phase for each of the two clean-up deletes. They run after the text is
# returned (#345), so the limit no longer sits on any dictation, only on how long a
# pending clean-up can hold up the end of the process (see
# SonioxAsyncTranscriber._delete_from_server). Measured deletes took ~0.13 s, the
# slowest of some 120 took 0.43 s.
SONIOX_ASYNC_DELETE_TIMEOUT_SECONDS = 5.0

# ===== SONIOX LIVE (WEBSOCKET RT) SETTINGS =====
# Live-streaming API: audio is sent in real-time during recording.
# After stop, finalize returns the transcript in milliseconds.
SONIOX_WS_URL = "wss://stt-rt.soniox.com/transcribe-websocket"
SONIOX_RT_MODEL = "stt-rt-v6"
SONIOX_LIVE_FINALIZE_DELAY = 0.2    # Seconds of silence to send before finalize
# Max seconds to wait for the text once the stopped recording is saved, for whatever is still
# missing then: the connection, audio not sent yet, the answer. After that the text comes
# from the saved recording. Not shorter: Soniox took 7.5 s for a 12 s dictation that
# reached it all at once (#251).
SONIOX_LIVE_FINALIZE_TIMEOUT = 10.0
# How often the session looks for new audio while no answer comes in. A chunk is 64 ms.
SONIOX_LIVE_POLL_SECONDS = 0.03
# Max seconds ws.close() waits for Soniox to drop the connection once the
# closing handshake is under way (#345). After `finished` Soniox answered the
# close within 11-76 ms but kept the connection open ~1.1 s. The text does not wait
# for it, and nothing else needs the connection any more.
SONIOX_LIVE_CLOSE_TIMEOUT = 0.2

# ===== SONIOX ENDPOINTING (#121) =====
# Optional fine-tuning of Soniox's real-time endpoint detector, for the Live
# (WebSocket) path only -- the async REST API has no endpointing concept. DEFAULT
# is all-None -> nothing is sent, so the Live WS config JSON stays byte-identical
# to before and Soniox applies its own defaults. Values come from an optional
# "soniox_endpointing" block in personal_settings.json (same file as vocabulary
# and push_to_talk); any out-of-range/wrong-typed field warns and is dropped
# (never sent) so an invalid value can never reach -- and be rejected by --
# Soniox mid-session. enable_endpoint_detection stays True unconditionally
# (already sent, transcriber.py); these only tune the detector it turns on.
# Ranges/defaults per the Soniox docs, re-checked for v6 2026-11:
#   endpoint_sensitivity              number  -1.0..1.0  default 0.0  (v5+;   lower waits longer -> dictation-friendly)
#   endpoint_latency_adjustment_level integer 0..3       default 0    (v5+;   higher ends sentences sooner)
#   max_endpoint_delay_ms             number  500..3000  default 2000 (v4+;   hard cap on wait after speech ends)
# Left unset: nobody has measured better values for dictation, so Soniox's own
# defaults stay (#122).
SONIOX_ENDPOINT_SENSITIVITY = None
SONIOX_ENDPOINT_LATENCY_ADJUSTMENT_LEVEL = None
SONIOX_MAX_ENDPOINT_DELAY_MS = None


def soniox_live_endpointing_params() -> dict:
    """Configured Soniox endpointing params, ready to merge into the Live
    WebSocket config JSON (#121). Empty dict when nothing is configured, so the
    caller's config stays byte-identical to before. Live path only -- the async
    REST API has no endpointing fields, so nothing here is ever sent there.
    Uses `is not None` (not truthiness) so an explicit 0.0/0 is included."""
    params = {}
    if SONIOX_ENDPOINT_SENSITIVITY is not None:
        params["endpoint_sensitivity"] = SONIOX_ENDPOINT_SENSITIVITY
    if SONIOX_ENDPOINT_LATENCY_ADJUSTMENT_LEVEL is not None:
        params["endpoint_latency_adjustment_level"] = SONIOX_ENDPOINT_LATENCY_ADJUSTMENT_LEVEL
    if SONIOX_MAX_ENDPOINT_DELAY_MS is not None:
        params["max_endpoint_delay_ms"] = SONIOX_MAX_ENDPOINT_DELAY_MS
    return params


# The four deliverable stop actions -- the only valid D-029 toggle partners. A
# frozenset on purpose: membership only, the action ORDER stays with
# DEFAULT_HOTKEYS (D-019). cancel_recording is deliberately absent: a toggle
# that discards would be a different feature (D-029).
TOGGLE_STOP_ACTIONS = frozenset({
    'stop_recording_clipboard', 'stop_recording_send',
    'stop_recording_no_insert', 'stop_recording_keyboard'})


def _is_toggle_pair(actions) -> bool:
    """True when `actions` is exactly start_recording plus one stop action --
    the one state-resolved duplicate D-029 exempts from collision detection:
    the recording state decides which of the two fires, so neither loses
    silently. Anything else -- three sharers, cancel_recording, a non-stop
    action, two stops without start -- keeps colliding exactly as before."""
    return (len(actions) == 2 and 'start_recording' in actions
            and set(actions) - {'start_recording'} <= TOGGLE_STOP_ACTIONS)


def apply_hotkey_overrides(defaults: dict, raw: dict) -> tuple:
    """Return (effective_hotkeys, warnings) for the #55 'hotkeys' override block.

    Pure and side-effect-free (no logging, no globals) so it is unit-testable and
    IS the production loader: config calls it verbatim. `defaults` is HOTKEYS
    (action -> combo string); `raw` is the parsed personal_settings 'hotkeys'
    object. Every rejected entry leaves that action's default in force -- never a
    startup abort (stability, VISION principle #1). A combo colliding with another
    action's effective binding is dropped (the default stays) -- with one
    exemption: start_recording plus exactly one stop action may share a combo,
    the D-029 toggle pair, where the recording state decides which one fires.
    Never raises.

    One action binds one combo (D-024). The one list-shaped remnant is a boundary
    compat rule: a ONE-element list -- what the F-key preset AND every settings-
    window rebind of cancel_recording/exit_program used to write -- collapses to
    its string without a warning, so an update never resets a key a user is still
    pressing. Any other list is rejected like every other bad entry.
    """
    warnings = []
    effective = copy.deepcopy(defaults)
    overridden = set()

    for action, value in raw.items():
        if action.startswith('_'):
            continue   # JSON-comment convention (e.g. "_comment"); never an action
        if action not in defaults:
            warnings.append(
                f"hotkeys: unknown action '{action}' -- ignored "
                f"(valid: {', '.join(sorted(defaults))})")
            continue

        # D-024: one action binds one combo. A ONE-element list is the single
        # legacy shape that still loads -- the F-key preset wrote
        # "cancel_recording": ["ctrl+f9"] into user files, and so did the settings
        # window on every rebind of those two actions; an update must not silently
        # reset such a key (VISION principle #1). It collapses here, before
        # validation, so from this point there is one value shape.
        if isinstance(value, list):
            if len(value) != 1:
                warnings.append(
                    f"hotkeys.{action}: an action binds exactly one combo; "
                    f"keeping default")
                continue
            value = value[0]

        if not isinstance(value, str) or not value.strip():
            warnings.append(
                f"hotkeys.{action}: '{value}' is not a non-empty combo string; "
                f"keeping default")
            continue
        try:
            _mods, key = parse_hotkey_lexical(value)
        except HotkeyParseError as e:
            warnings.append(
                f"hotkeys.{action}: '{value}' is not a valid combo ({e}); "
                f"keeping default")
            continue
        if classify_key(key) == KEY_INVALID:
            warnings.append(
                f"hotkeys.{action}: '{value}' has an unrecognized key '{key}'; "
                f"keeping default")
            continue
        # The two rejected classes (D-030): the dead combos of #325 (ctrl with
        # pause/scrolllock, both VK_CANCEL to Windows), and the combos whose
        # keystroke collision is invisible from the outside -- the tool's own
        # paste (ctrl+v) and the German AltGr combos. Rejected per entry, before
        # the collision loop, so neither can alias into the effective set.
        reason = combo_rejection_reason(_mods, key)
        if reason:
            warnings.append(
                f"hotkeys.{action}: '{value}' -- {reason}; keeping default")
            continue
        # One spelling for every effective combo (#272/#275): modifiers in the
        # fixed order ctrl, alt, shift, win, aliases and case collapsed, inner
        # spaces dropped. The registrar strips and parses either way -- this is
        # for everything that compares or shows the string: the shared-prefix
        # detection of the console lead, the display formatter, the settings
        # app's diff against the defaults, and the duplicate check below.
        effective[action] = canonical_combo(value)
        overridden.add(action)

    # ---- duplicate detection on the EFFECTIVE set --------------------------
    # Canonical form of a combo: (modifier_bitmask_incl_NOREPEAT, key_token) from
    # the pure parse -- case- and modifier-order-independent, matching what
    # RegisterHotKey collides on for every statically resolvable key. Run on the
    # effective set (not the raw defaults) so "free a default key, then reuse it"
    # is not a false positive.
    #
    # Revert every overridden action that collides, until no collision involves an
    # override. Defaults are mutually collision-free in the shipped config, so this
    # converges (in practice one pass); a default is never mutated. With one combo
    # per action (D-024) a shared canonical form always means two *different*
    # actions, so there is one thing to report; reverting in the canonical action
    # order (D-019) keeps the warnings identical from run to run. The one group
    # that is no collision is the D-029 toggle pair (_is_toggle_pair): it is left
    # standing, so a revert can at most create another exempt pair -- convergence
    # is unchanged.
    while True:
        groups = {}
        for act, combo in effective.items():
            groups.setdefault(parse_hotkey_lexical(combo), []).append(act)
        colliding = {a for acts in groups.values()
                     if len(acts) > 1 and not _is_toggle_pair(acts)
                     for a in acts}
        to_revert = [a for a in effective if a in colliding and a in overridden]
        if not to_revert:
            break
        for a in to_revert:
            effective[a] = defaults[a]
            overridden.discard(a)
            warnings.append(
                f"hotkeys.{a}: combo collides with another action; keeping default")

    return effective, warnings


def mistrigger_key_map(hotkeys: dict, candidates, start_action='start_recording') -> list:
    """Ordered [(key_token, action)] pairs for the mis-trigger safety net (#152).

    The net runs when the start hotkey fires while a recording is already going,
    and asks which stop key is physically down -- so it needs the key token of
    each candidate action's EFFECTIVE combo, not the shipped letters. Pure, and
    raising on no value shape apply_hotkey_overrides can produce, so it can be
    built at call time (which is what lets a rebind reach it at all) and
    unit-tested without Windows.

    Emitted in `hotkeys` iteration order -- the canonical action order (D-019),
    so the net carries no second copy of it -- filtered to `candidates` (any
    container supporting `in`). Two entries are skipped:

    - A token borne by more than one candidate: polling a key cannot tell which
      action was meant, so ALL its bearers drop out. Distinct combos can share a
      token ('ctrl+alt+a' and 'alt+a'), so keying a dict by token would instead
      silently swallow every bearer but one.
    - A token equal to the start action's own: that key is physically down on
      every second press of the start hotkey, so an entry on it would stop the
      running recording every single time. (With a D-029 toggle pair this is the
      partner's own token, so the partner never sits in the net -- its stop runs
      through the toggle dispatch in on_start_recording instead.)

    Both rules together can empty the map -- the shipped F-key preset
    (settings_io.PRESET_FKEYS: start on bare f9, f10 borne by three deliver
    actions, f9 by two more) is exactly that case. The net is then deliberately
    inert rather than firing the wrong action; the release-wait guards, not this
    net, are what that preset gains from #152.

    Defensive by construction for shapes the loader cannot produce (a
    hand-edited default): an unparseable combo drops that one entry rather than
    the whole map, a candidate absent from `hotkeys` yields no entry, and a
    missing or unparseable start action just means no exemption.
    """
    try:
        _mods, start_key = parse_hotkey_lexical(hotkeys[start_action])
    except (KeyError, HotkeyParseError):
        start_key = None

    bearers = {}   # key_token -> [action, ...], in canonical action order
    for action in hotkeys:
        if action not in candidates:
            continue
        try:
            _mods, key = parse_hotkey_lexical(hotkeys[action])
        except HotkeyParseError:
            continue
        bearers.setdefault(key, []).append(action)

    return [(key, actions[0]) for key, actions in bearers.items()
            if len(actions) == 1 and key != start_key]


def toggle_stop_action(hotkeys: dict) -> "str | None":
    """The stop action sharing start_recording's combo -- the D-029 toggle
    partner -- or None when no pair is configured.

    Pure and never raising, like mistrigger_key_map beside it: derived from the
    EFFECTIVE hotkeys at call time, never stored, so every consumer -- the
    already-recording dispatch, the registration plan, the settings app's
    capture feedback -- reads the same truth. Combos are compared in parsed
    form, the same form the collision loop groups by, so the acceptance rule and
    this derivation can never disagree about what a pair is.

    Defensive for shapes apply_hotkey_overrides cannot produce: a missing or
    unparseable start means no pair, an unparseable stop entry is skipped, and
    more than one stop on the start combo yields None rather than an arbitrary
    pick.
    """
    try:
        start = parse_hotkey_lexical(hotkeys['start_recording'])
    except (KeyError, HotkeyParseError):
        return None
    partners = []
    for action in hotkeys:
        if action not in TOGGLE_STOP_ACTIONS:
            continue
        try:
            if parse_hotkey_lexical(hotkeys[action]) == start:
                partners.append(action)
        except HotkeyParseError:
            continue
    return partners[0] if len(partners) == 1 else None


def hotkey_registration_plan(hotkeys: dict) -> list:
    """[(action, combo)] pairs to hand RegisterHotKey, in `hotkeys` iteration
    order (the canonical action order, D-019): every action, minus a D-029
    toggle partner, skipped BY NAME. Its combo is already in the list as
    start_recording, and a second RegisterHotKey on the same combo would fail
    with 1409 -- the skip is what keeps expected_count, and with it the
    "All hotkeys registered" check, honest. Pure, like toggle_stop_action
    beside it, so the ladder can hold the dedupe that _register_hotkeys itself
    (Win32-only) puts out of its reach."""
    partner = toggle_stop_action(hotkeys)
    return [(action, combo) for action, combo in hotkeys.items()
            if action != partner]


# ===== PUSH-TO-TALK (#66) =====
# Opt-in, DEFAULT OFF. The gesture is: tap the trigger modifier, release, then
# press-and-HOLD it; recording runs while held, releasing inserts. Built on
# GetAsyncKeyState polling (no low-level keyboard hook -- the hook was removed
# in early 2026 because Modern Standby silently invalidated it). These are the
# defaults; the optional "push_to_talk" block of personal_settings.json (same
# file as the vocabulary) overrides any of them. Bad values warn and keep
# the default. thoughtborne.py imports the (already-overridden) values.
PTT_ENABLED = False          # master switch; default off (the gesture reads every trigger press)
PTT_TRIGGER = "lctrl"        # lctrl (default) | rctrl | lalt
PTT_INSERT = "clipboard"     # clipboard (default) | type (fallback) | send | no_insert
PTT_TAP_WINDOW_S = 0.30      # max gap from first release to second press
PTT_MIN_HOLD_S = 0.20        # second press must be held this long before recording starts
PTT_RELEASE_TAIL_S = 0.15    # keep recording this long after release (anti-clip)

# Allowed trigger names -> raw VK code. lctrl is the spike's recommended primary
# (bottom-left, blind-reachable); rctrl is the AltGr-safe fallback; lalt is
# offered for owner adaptability despite its Alt-menu-flash quirk.
_PTT_TRIGGER_VK = {"lctrl": 0xA2, "rctrl": 0xA3, "lalt": 0xA4}
PTT_TRIGGER_VK = _PTT_TRIGGER_VK[PTT_TRIGGER]

# Captured during the single personal_settings parse below, applied after the
# HOTKEYS defaults are defined (#55). Stays None when the file/block is absent.
_hotkeys_override = None
_personal_settings_path = SCRIPT_DIR / "personal_settings.json"

# Every top-level block of personal_settings.json that either program reads:
# config reads seven of them below, and `ui` is read by the settings app alone
# (ui.language). `ui` belongs here anyway -- the two programs read one file
# surface, documented once in personal_settings.example.json, so the gate below
# has to speak for the whole of it or the tool would warn about the block the
# app writes on every language toggle (D-026: reading is identical in both
# programs). The ladder holds this tuple against the example file and against
# the `_settings.get(...)` reads and the SWITCHES below, so it cannot become a second
# truth (#327).
KNOWN_SETTINGS_BLOCKS = ("defaults", "hotkeys", "push_to_talk",
                         "soniox_endpointing", "sounds", "ui", "updates",
                         "vocabulary")

# What `updates` becomes when it, or the whole file, cannot be read. The one block that
# does not fall back to its default: an opt-out must not get lost that way (D-037).
_UPDATES_OFF = {"check": False}


def _load_personal_settings(path):
    """Read personal_settings.json once, tolerantly (#206).

    Returns (values, warnings): the parsed top-level dict ({} when the file is
    absent, only `updates` switched off when it is unusable, see _UPDATES_OFF) and
    human-readable warning strings for IMPORT_WARNINGS.
    Never raises -- this is the one config file users are invited to hand-edit,
    and a hand-editing mistake must never cost a start (VISION principle #1);
    before #206 a cp1252 file aborted `import config` and took the tool AND the
    settings app that would repair it down with it.

    Decoded as utf-8-sig, exactly like settings_io.read_personal_settings, so the
    tool and the settings app can never disagree on what the bytes mean (D-002,
    and the "can never show ON for a file the tool reads as OFF" invariant
    read_ptt_enabled states about itself). The file is still read exactly once,
    at import, so D-002's timing contract is untouched.

    Every top-level entry is gated here, once, for both programs (#327): an
    unknown block name warns -- with difflib's nearest known name where one is
    close enough, the `hotkyes` typo -- and a known block of the wrong type
    warns and is dropped (`updates` is switched off instead, see _UPDATES_OFF).
    A `_`-prefixed key is the JSON-comment convention and
    is user land: never named, never type-checked, whatever it holds. An
    explicit `null` is not a mistake either ("no personalization"), so it stays
    silent and reads like an absent block everywhere below.

    That gate is D-026's gapless warn duty, and it stops at warning: the reader
    never writes, so the file keeps what it has until a deliberate save. The
    DROP is what `vocabulary` needs -- it is the one block whose consumers
    dereference it blindly (both Soniox constructors call .get('terms', []) on
    it) -- and it costs nothing for the rest, so every read below this point
    finds a dict or nothing.
    """
    warnings = []
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}, warnings   # absent file: the normal, silent default state
    except OSError as e:
        warnings.append(f"Could not load {path.name}: {e}")
        return {"updates": _UPDATES_OFF}, warnings
    if raw.startswith(b"\xef\xbb\xbf"):
        # PowerShell 5.1 and older Notepads write this by default. Tolerated, but
        # said out loud: before #206 it silently disabled every personalization
        # while the settings app kept displaying all of it as active.
        warnings.append(
            f"{path.name} starts with a UTF-8 byte-order mark (BOM); tolerated")
    try:
        values = json.loads(raw.decode("utf-8-sig"))
    except ValueError as e:
        # ValueError covers json.JSONDecodeError AND UnicodeDecodeError; the old
        # `except (json.JSONDecodeError, OSError)` missed the latter entirely.
        warnings.append(f"Could not load {path.name}: {e}")
        return {"updates": _UPDATES_OFF}, warnings
    if not isinstance(values, dict):
        warnings.append(
            f"{path.name} must be a JSON object at the top level; ignoring the "
            f"file (got {type(values).__name__})")
        return {"updates": _UPDATES_OFF}, warnings
    for key, value in list(values.items()):   # list(): the loop deletes entries
        if key.startswith("_"):
            continue
        if key not in KNOWN_SETTINGS_BLOCKS:
            hint = difflib.get_close_matches(key, KNOWN_SETTINGS_BLOCKS, n=1)
            warnings.append(
                f"personal_settings: unknown block '{key}' -- ignored"
                + (f"; did you mean '{hint[0]}'?" if hint else
                   f" (known blocks: {', '.join(KNOWN_SETTINGS_BLOCKS)})"))
        elif value is not None and not isinstance(value, dict):
            if key == "updates":
                values[key], result = _UPDATES_OFF, "not checking for a newer release"
            else:
                del values[key]
                result = "ignoring"
            warnings.append(
                f"personal_settings '{key}' must be an object; "
                f"{result} (got {type(value).__name__})")
    return values, warnings


_settings, _ps_warnings = _load_personal_settings(_personal_settings_path)
IMPORT_WARNINGS.extend(_ps_warnings)


def effective_soniox_context(vocabulary):
    """The context object actually sent to Soniox, from a parsed vocabulary block.

    The `_`-prefix comment convention holds for the whole file, inside a block too
    (#329): a `_comment` there is the user's prose, not vocabulary, and it used to
    reach Soniox verbatim as context on both engines. It is dropped here, at the one
    place the effective context comes into being, so both send sites and both
    "Context enabled: N terms" log lines describe the same object. The file on disk
    keeps its comments (user land, D-026); only what goes out is filtered, and
    silently -- a comment is not a discarded setting, exactly like the loader's
    top-level `_` skip.

    Returns a NEW dict (the parsed settings are never mutated), or None when nothing
    sendable is left: an absent block, an explicit null, or a block holding only
    comments. "No context" keeps exactly one shape that way -- the collapse
    read_version applies to an empty version string -- and both consumers already
    gate on it, so a comment-only block sends no context field at all rather than an
    empty one.

    Filtering is one level deep, the level the convention is documented on: the
    block's own keys. Pure and side-effect-free like apply_hotkey_overrides, so the
    context size guard (#286) can measure this return value instead of re-deriving
    what is sent.
    """
    if not isinstance(vocabulary, dict):
        return None
    effective = {k: v for k, v in vocabulary.items() if not k.startswith("_")}
    return effective or None


# Warn threshold for the effective Soniox context, in CHARACTERS of the serialized
# object -- not the token number that happens to sit right beside it. Soniox
# documents an 8,000-token limit (~10,000 characters) and rejects an oversized
# context outright (HTTP 400 invalid_request, the WebSocket path included), which on
# soniox-live breaks every dictation and surfaces as a service error that never
# points at the file the user edited (#286). 7,500 keeps a deliberate margin under
# the documented equivalence: 1.25 characters per token is tight for German
# vocabulary with umlauts, where the real token count can run out earlier.
SONIOX_CONTEXT_WARN_CHARS = 7500


def soniox_context_size_warning(context):
    """One warning string when the effective Soniox context risks the service limit,
    else None (#286).

    Measures len(json.dumps(context, ensure_ascii=False)): the characters the service
    tokenizes, and what the async request actually sends (httpx encodes JSON with
    ensure_ascii=False) -- ASCII escaping would count an umlaut six times without
    making the estimate any better, and the safety margin belongs in the threshold
    rather than in a skewed measurement. The input comes out of json.loads (the loader
    drops non-dict blocks first), so dumps cannot raise here: even NaN and lone
    surrogates round-trip, and a guard against nothing would be exactly the decoration
    this codebase refuses. None in, None out -- with no context there is nothing the
    service could reject, which is why measuring AFTER the comment filter is what makes
    a comment-only block silent here too. Pure like effective_soniox_context, so the
    threshold cases are unit-testable; warn-never-block lives at the call site, where
    the context goes out unchanged either way.
    """
    if context is None:
        return None
    size = len(json.dumps(context, ensure_ascii=False))
    if size <= SONIOX_CONTEXT_WARN_CHARS:
        return None
    return (
        f"vocabulary: the Soniox context serializes to {size} characters; the "
        f"service limit is 8,000 tokens (roughly 10,000 characters -- a character "
        f"count only estimates tokens, so the limit can arrive earlier). Over it "
        f"Soniox rejects the request outright, and every dictation on a Soniox "
        f"engine fails. The context is sent unchanged; trim the vocabulary block "
        f"of personal_settings.json to stay clearly below the limit")


# The "vocabulary" block of the optional personal_settings.json in the project root
# (format: personal_settings.example.json). Personalization is user-specific (names,
# project terms etc.) and therefore kept out of the repository. A missing or invalid
# file, no "vocabulary" block, or a block holding nothing but comments all leave
# SONIOX_CONTEXT None, and no personalization is sent to the Soniox API.
SONIOX_CONTEXT = effective_soniox_context(_settings.get("vocabulary"))

# Size guard (#286): measured on SONIOX_CONTEXT itself, the exact object both send
# sites read -- warn, never block; nothing is truncated or held back.
_ctx_size_warning = soniox_context_size_warning(SONIOX_CONTEXT)
if _ctx_size_warning:
    IMPORT_WARNINGS.append(_ctx_size_warning)


def elevenlabs_keyterms(context):
    """The vocabulary terms ElevenLabs accepts, and one warning for the rest (#343).

    ElevenLabs reads the same `terms` list as the Soniox engines, but where Soniox
    only limits the context as a whole, ElevenLabs judges every term -- and one term
    it refuses fails the whole request with HTTP 400, so a list that works on Soniox
    would fail every dictation there, restart or not. Each rule below is one the
    service was measured to enforce that way (2026-11-17): after spaces are collapsed
    and the ends trimmed (the service does the same), a term must not be empty, may
    have at most 50 characters (characters, not bytes) and at most 4 spaces, and must
    not contain any of < > { } [ ] \\; at most 1,000 distinct terms per request. The
    terms are sent in that normalized form, duplicates once.

    `context` is the effective vocabulary (SONIOX_CONTEXT). Returns (terms, warning):
    the list to send -- empty when there is nothing -- and one warning string when
    anything was left out, else None. A `terms` value that is not a list, and an entry
    that is not a string, are left out as well. Pure, so every rule is unit-testable;
    the Soniox engines keep receiving the list unchanged.
    """
    raw = context.get("terms") if isinstance(context, dict) else None
    if raw is None:
        return [], None
    if not isinstance(raw, list):
        raw, dropped = [], [raw]
    else:
        dropped = []
    terms = []
    for entry in raw:
        term = " ".join(entry.split()) if isinstance(entry, str) else ""
        if (not term or len(term) > 50 or term.count(" ") > 4
                or any(c in '<>{}[]\\' for c in term)):
            dropped.append(entry)
        elif term not in terms:
            terms.append(term)
    dropped.extend(terms[1000:])
    terms = terms[:1000]
    if not dropped:
        return terms, None
    names = ", ".join(repr(str(term)[:40]) for term in dropped[:3])
    if len(dropped) > 3:
        names += f" and {len(dropped) - 3} more"
    return terms, (
        f"vocabulary: {len(dropped)} term(s) break ElevenLabs' rules for key terms "
        f"(not empty, at most 50 characters and five words, none of < > {{ }} [ ] \\, "
        f"at most 1,000 terms in all) and are not sent to ElevenLabs Scribe: {names}. "
        f"The Soniox engines still get them; shorten or remove them in "
        f"personal_settings.json to end this warning")


# What the ElevenLabs engine sends as keyterms. The warning only reaches users who have
# an ElevenLabs key: whoever dictates on Soniox alone loses nothing over such a term.
ELEVENLABS_KEYTERMS, _keyterms_warning = elevenlabs_keyterms(SONIOX_CONTEXT)
if _keyterms_warning and ELEVENLABS_API_KEY:
    IMPORT_WARNINGS.append(_keyterms_warning)

# Push-to-talk override (#66): read from the same _settings dict so the
# file is parsed once. Absent block or any invalid field -> the default
# beside the constant above stays in force.
_ptt_cfg = _settings.get("push_to_talk", {})
if isinstance(_ptt_cfg, dict):
    # Honor "enabled" only as a real JSON boolean: bool("false") is True
    # in Python, so a quoted-string value would silently switch on this
    # off-by-default feature that reads every trigger press.
    _en = _ptt_cfg.get("enabled", PTT_ENABLED)
    if isinstance(_en, bool):
        PTT_ENABLED = _en
    else:
        IMPORT_WARNINGS.append(
            f"push_to_talk.enabled '{_en}' invalid (need a JSON boolean true/false); "
            f"using {PTT_ENABLED}")

    _trig = str(_ptt_cfg.get("trigger", PTT_TRIGGER)).lower()
    if _trig in _PTT_TRIGGER_VK:
        PTT_TRIGGER, PTT_TRIGGER_VK = _trig, _PTT_TRIGGER_VK[_trig]
    else:
        IMPORT_WARNINGS.append(
            f"push_to_talk.trigger '{_trig}' unknown; using '{PTT_TRIGGER}'")

    _ins = str(_ptt_cfg.get("insert", PTT_INSERT)).lower()
    if _ins in ("type", "clipboard", "send", "no_insert"):
        PTT_INSERT = _ins
    else:
        IMPORT_WARNINGS.append(
            f"push_to_talk.insert '{_ins}' unknown; using '{PTT_INSERT}'")

    # Thresholds: accept positive numbers only; reject 0, negatives,
    # bools, and non-numbers (a stray double-tap firing a 0 s recording
    # is exactly what the min-hold guards against).
    for _name, _key in (("PTT_TAP_WINDOW_S", "tap_window_s"),
                         ("PTT_MIN_HOLD_S", "min_hold_s"),
                         ("PTT_RELEASE_TAIL_S", "release_tail_s")):
        _v = _ptt_cfg.get(_key)
        if isinstance(_v, (int, float)) and not isinstance(_v, bool) and _v > 0:
            globals()[_name] = float(_v)
        elif _v is not None:
            IMPORT_WARNINGS.append(
                f"push_to_talk.{_key} '{_v}' invalid (need a positive number); "
                f"using {globals()[_name]}")

# The plain on/off settings, "<block>.<key>": the shipped value. The settings window shows
# each as a checkbox; saving, reset and backup follow from this table (settings_io).
SWITCHES = {
    "sounds.microphone_alarm": MIC_ALARM_ENABLED,
    "updates.check": UPDATE_CHECK_ENABLED,
}


def read_switch(settings, name):
    """(value, warning) of one of the SWITCHES in what _load_personal_settings returned.
    The tool and the settings window both read by it: only a JSON true or false counts.
    Anything else gives the shipped value, except for `updates.check`, where it counts as
    off: an opt-out must not get lost that way (D-037)."""
    block, key = name.split(".")
    value = (settings.get(block) or {}).get(key, SWITCHES[name])
    if isinstance(value, bool):
        return value, None
    used = False if name == "updates.check" else SWITCHES[name]
    return used, (f"{name} '{value}' invalid (need a JSON boolean true/false); "
                  f"using {used}")


MIC_ALARM_ENABLED, _alarm_warning = read_switch(_settings, "sounds.microphone_alarm")
UPDATE_CHECK_ENABLED, _check_warning = read_switch(_settings, "updates.check")
IMPORT_WARNINGS.extend(w for w in (_alarm_warning, _check_warning) if w)

# Soniox endpointing override (#121): optional fine-tuning of the
# Live-path endpoint detector, read from the same _settings dict. An
# absent block or any invalid field leaves the None default in force, so
# nothing is sent for that field and the WS config JSON is byte-identical
# to today. Validated client-side so an out-of-range value never reaches
# Soniox (which would reject it and could drop the live session).
_ep_cfg = _settings.get("soniox_endpointing", {})
if isinstance(_ep_cfg, dict):
    # endpoint_sensitivity: number in -1.0..1.0. Reject bool (True/False
    # are ints in Python and would slip past isinstance + the range).
    # 0.0 is a VALID explicit value -> use `is not None`, never truthiness,
    # so an explicitly configured 0.0 is honored and sent (not dropped).
    _sens = _ep_cfg.get("endpoint_sensitivity")
    if isinstance(_sens, (int, float)) and not isinstance(_sens, bool) and -1.0 <= _sens <= 1.0:
        SONIOX_ENDPOINT_SENSITIVITY = float(_sens)
    elif _sens is not None:
        IMPORT_WARNINGS.append(
            f"soniox_endpointing.endpoint_sensitivity '{_sens}' invalid "
            f"(need a number -1.0..1.0); not sending it")

    # endpoint_latency_adjustment_level: integer 0..3 (strict int; reject
    # bool and float so a stray 1.0 or True can't be sent as a level).
    _lvl = _ep_cfg.get("endpoint_latency_adjustment_level")
    if isinstance(_lvl, int) and not isinstance(_lvl, bool) and 0 <= _lvl <= 3:
        SONIOX_ENDPOINT_LATENCY_ADJUSTMENT_LEVEL = _lvl
    elif _lvl is not None:
        IMPORT_WARNINGS.append(
            f"soniox_endpointing.endpoint_latency_adjustment_level '{_lvl}' invalid "
            f"(need an integer 0..3); not sending it")

    # max_endpoint_delay_ms: number in 500..3000, sent as an integer ms.
    _delay = _ep_cfg.get("max_endpoint_delay_ms")
    if isinstance(_delay, (int, float)) and not isinstance(_delay, bool) and 500 <= _delay <= 3000:
        SONIOX_MAX_ENDPOINT_DELAY_MS = int(_delay)
    elif _delay is not None:
        IMPORT_WARNINGS.append(
            f"soniox_endpointing.max_endpoint_delay_ms '{_delay}' invalid "
            f"(need a number 500..3000); not sending it")

# Hotkey overrides (#55): capture the optional "hotkeys" block here (so the
# file is parsed once) and apply it after the HOTKEYS defaults are defined
# below -- the defaults don't exist yet at this point in the module. The block's
# SHAPE is settled by the loader above (#327), which warns about a non-object
# and drops it, so what arrives here is a dict or nothing.
_hotkeys_override = _settings.get("hotkeys")

# Default engine override (#55): defaults.api must be one of AVAILABLE_APIS,
# else warn and keep DEFAULT_API. Same warn-and-keep pattern as the blocks
# above; DEFAULT_API and AVAILABLE_APIS are defined far above this block.
_defaults_cfg = _settings.get("defaults", {})
if isinstance(_defaults_cfg, dict):
    _api = _defaults_cfg.get("api")
    if _api is not None:
        if isinstance(_api, str) and _api in AVAILABLE_APIS:
            DEFAULT_API = _api
            DEFAULT_API_IS_EXPLICIT = True   # outranks the #193 memory
        else:
            # An invalid value leaves the flag False, so the remembered
            # engine applies (#193) -- both outcomes are "not what you
            # typed", and this is the friendlier of the two.
            IMPORT_WARNINGS.append(
                f"defaults.api '{_api}' unknown (need one of "
                f"{AVAILABLE_APIS}); not applied -- starting on the "
                f"remembered engine or '{DEFAULT_API}'")

# ===== LOGGING =====
LOG_MAX_BYTES = 10 * 1024 * 1024  # 10MB
LOG_BACKUP_COUNT = 3
LOG_FORMAT = '%(asctime)s - %(levelname)s - [%(threadName)s] %(funcName)s - %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
# Bounded queue between the hotkey-listener-side logging call and the QueueListener
# thread that writes to the cmd console (#11). Sized for several seconds of sustained
# log bursts in normal use; when the cmd window stays in Mark-Mode longer than the
# queue can absorb, the newest console records are dropped (the file log keeps all).
LOG_CONSOLE_QUEUE_MAX = 200
# Pass as `extra=FILE_ONLY` on a log call to keep that record off the console while
# the file handler still records it unchanged (level + content preserved). The
# Cockpit console (#109) routes routine/technical lines this way instead of
# downgrading their level, so the file log stays complete.
FILE_ONLY = {'file_only': True}

# ===== UI SETTINGS =====
STATUS_UPDATE_INTERVAL = 5  # seconds
CLIPBOARD_RESTORE_DELAY = 0.1  # seconds

# ===== HOTKEYS =====
# German QWERTZ keyboard layout consideration:
# - 'y' key is where 'z' is on US keyboards
# Note: The bindable keys are letters, digits, F-keys, the navigation cluster,
#       arrows, the numpad, Pause and Scroll Lock (hotkey_parse.VK_MAP, #325) --
#       static VK codes, layout-independent, each bindable bare or with modifiers.
#       Special characters like '#' and non-ASCII letters like 'ä' or 'ü' can get
#       typed into some apps, and having no static VK code they would have to be
#       resolved against the ACTIVE layout at startup; they are rejected at config
#       time with a log warning (the action keeps its default). The old layout-
#       resolved override lane (VkKeyScanW) went with D-023 (#317); the self-test
#       default had already moved off the umlaut in #211 (D-012). One combo class
#       is rejected the same way: ctrl with pause or scrolllock -- held Ctrl turns
#       both keys into VK_CANCEL, so the combo would register but never fire (#325).
# Dict order = THE canonical action order (D-019): every surface -- console grid,
# strips, settings tab, registration log, README tables -- follows it by iteration.
DEFAULT_HOTKEYS = {
    'start_recording': 'ctrl+alt+w',           # W = Start recording
    'stop_recording_clipboard': 'ctrl+alt+a',  # A = Stop & insert (clipboard paste)
    'stop_recording_send': 'ctrl+alt+d',       # D = Stop & insert & SEND (press Enter)
    'stop_recording_no_insert': 'ctrl+alt+y',  # Y = Stop & process only (insert later)
    'stop_recording_keyboard': 'ctrl+alt+h',   # H = Stop & insert (keyboard typing)
    'cancel_recording': 'ctrl+alt+x',          # X = Cancel recording
    'pause_recording': 'ctrl+alt+p',           # P = Pause / resume the running recording (#350, D-034)
    'retry_last_failed': 'ctrl+alt+r',         # R = Retry last transcription (a failed one first)
    'switch_api': 'ctrl+alt+l',                # L = Cycle transcription APIs
    'select_engine_elevenlabs': 'ctrl+alt+shift+1',   # 1-5 = Select one engine directly (#355, D-038)
    'select_engine_soniox_live': 'ctrl+alt+shift+2',
    'select_engine_soniox': 'ctrl+alt+shift+3',
    'select_engine_groq_large': 'ctrl+alt+shift+4',
    'select_engine_groq': 'ctrl+alt+shift+5',
    'open_history': 'ctrl+alt+6',              # 6 = Open the history folder in Explorer (#50)
    'open_settings': 'ctrl+alt+g',             # G = Open the settings app (gear) (#164)
    'test_transcription': 'ctrl+alt+t',        # T = Test transcription
    'exit_program': 'ctrl+alt+4'               # 4 = Exit program
}

# Hotkey overrides (#55): DEFAULT_HOTKEYS is the pristine shipped scheme; the
# settings app (#144) needs it for its "Ctrl+Alt preset", reset, and the
# diff-vs-default write, so it must stay untouched in the namespace. HOTKEYS is
# the EFFECTIVE set the tool registers: a copy of the defaults with the optional
# personal_settings "hotkeys" block (captured during the single settings parse
# above) applied on top. The pure validator returns the effective set plus
# human-readable warnings; every rejected entry keeps that action's default and a
# combo that would collide with another action is dropped -- the one exception
# being the D-029 toggle pair, where start_recording and one stop action share a
# combo on purpose -- never a startup abort (VISION principle #1). Applying onto
# DEFAULT_HOTKEYS (which apply_hotkey_overrides never mutates) keeps a single
# source of truth and leaves runtime behavior identical.
HOTKEYS = copy.deepcopy(DEFAULT_HOTKEYS)
if _hotkeys_override:
    HOTKEYS, _hk_warnings = apply_hotkey_overrides(DEFAULT_HOTKEYS, _hotkeys_override)
    IMPORT_WARNINGS.extend(_hk_warnings)

# ===== QUEUE SETTINGS =====
OUTPUT_QUEUE_TIMEOUT = 0.5  # seconds