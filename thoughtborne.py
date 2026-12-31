#!/usr/bin/env python3
"""
Thoughtborne -- hotkey-driven voice-to-text for Windows.

Entry point of the tool. It wires together:
- the global Win32 hotkeys (RegisterHotKey, event-driven, so they survive
  sleep/wake) and the optional push-to-talk gesture (ptt_detector), polled
  from the recording loop;
- audio capture with its stall guards and crash-safety sidecar (audio_handler);
- the five transcription engines (transcriber): ElevenLabs Scribe v3 and the
  Soniox upload model, each sent after you stop; Soniox Live, streamed while
  you speak; Groq Whisper Large V3 Turbo and V3;
- parallel transcription workers feeding a sequential output queue, so
  inserts land in dictation order (output_handler): typed, clipboard, or
  clipboard plus Enter;
- the retry slot for a failed recording, the startup recovery of unfinished
  recordings, the console renderer (console_ui) and the settings app spawn
  (thoughtborne_settings, from Ctrl+Alt+G or on first run).

The engine at startup is the remembered last choice unless a `defaults.api`
pin outranks it (engine_memory, D-008); the shipped default is ElevenLabs
Scribe v3.
Windows-only by design: hotkeys, capture and insertion are Win32-bound
(VISION.md, "Non-goals").
"""

import os
import sys
import copy
import time
import queue
import signal
import logging
import threading
import datetime
import subprocess
from functools import partial
from pathlib import Path
from typing import List, Optional, NamedTuple, Tuple
from logging.handlers import RotatingFileHandler, QueueHandler, QueueListener

# Import our modules
import console_ui
import engine_memory
import release_check
import restart_signal
import settings_instance
from config import (
    LOG_FILE, LOG_FORMAT, LOG_DATE_FORMAT, LOG_MAX_BYTES, LOG_BACKUP_COUNT,
    LOG_CONSOLE_QUEUE_MAX, FILE_ONLY,
    HOTKEYS, STATUS_UPDATE_INTERVAL, MAX_PARALLEL_TRANSCRIPTIONS,
    SCRIPT_DIR, VERSION, VERSION_DISPLAY, VERSION_LOG, UPDATE_CHECK_ENABLED,
    DEFAULT_API, DEFAULT_API_IS_EXPLICIT, AVAILABLE_APIS, API_DISPLAY, ENGINE_TOKENS,
    ENGINE_ACTIONS,
    engine_has_key, ALLOW_SECOND_INSTANCE,
    ARCHIVE_FOLDER, HISTORY_FOLDER,
    migrate_legacy_archives, replay_import_warnings, mistrigger_key_map,
    toggle_stop_action, hotkey_registration_plan,
    PTT_ENABLED, PTT_TRIGGER, PTT_TRIGGER_VK, PTT_INSERT,
    PTT_TAP_WINDOW_S, PTT_MIN_HOLD_S, PTT_RELEASE_TAIL_S,
    RECORDING_LOOP_STALE_SECONDS,
)
from hotkey_manager import HotkeyManager, is_key_pressed, is_vk_pressed, VK_RMENU
from hotkey_parse import combo_keys, format_combo
from ptt_detector import PttDetector, KeyboardSnapshot, PttAction
from audio_handler import (
    AudioRecorder, recover_partial_files,
    write_retry_marker, recover_salvaged_recordings,
    delete_retry_marker, delete_superseded_retry_markers,
    play_engine_not_selected,
    is_retry_marker_announced, mark_retry_marker_announced,
    _RECOVERED_ARCHIVE_RE,
)
from transcriber import (
    create_transcriber,
    engine_code,
    MissingAPIKeyError,
    GroqTranscriber,
    SonioxLiveTranscriber,
    SonioxAsyncTranscriber,
    ElevenLabsTranscriber,
    _ErrorTag,
    _one_line_error,
    _httpx_exc_reason,
)
from output_handler import OutputManager, TranscriptionTask


def _build_ptt_foreign_vks() -> frozenset:
    """Curated set of virtual-key codes that DISARM the push-to-talk gesture (#66).

    "Foreign" = any key the user might press as part of a real chord (Ctrl+C,
    Ctrl+S, ...) or that simply means "this is not a bare trigger tap". Polled
    one by one with GetAsyncKeyState during the brief arming window only --
    GetAsyncKeyState is live/async (it is the project's standby-safe primitive),
    unlike GetKeyboardState which lags on a thread that does not pump messages
    (the recording loop does not).

    The base set EXCLUDES the keys that must never count as foreign on any
    configuration: the combined and both side-specific Ctrl codes (0x11/0xA2/
    0xA3 -- a bare Left-Ctrl press also sets the combined bit) and Right-Alt
    (0xA5, handled separately as the AltGr blocker). The ACTIVE trigger VK is
    additionally removed per instance in _ptt_foreign_key_down(), so a bare
    trigger press never reads as its own foreign key -- this matters when the
    trigger is Left-Alt (0xA4), which is in this base set. Everything else --
    letters, digits, the other modifiers, OEM punctuation, space, the
    nav/function block, the numpad, Pause and Scroll Lock -- disarms.
    """
    vks = set()
    vks.update(range(0x41, 0x5B))   # A-Z
    vks.update(range(0x30, 0x3A))   # 0-9
    vks.update({0x10, 0x5B, 0x5C})  # Shift (combined), Left/Right Win
    vks.add(0xA0); vks.add(0xA1)    # Left/Right Shift (side-specific)
    vks.add(0xA4)                   # Left-Alt (removed per-instance when it is the trigger)
    vks.add(0x20)                   # Space
    vks.update({0x08, 0x09, 0x0D, 0x1B})  # Backspace, Tab, Enter, Esc
    vks.update(range(0x21, 0x2F))   # PageUp/Down, End, Home, arrows, Ins, Del, ...
    vks.update(range(0x60, 0x70))   # numpad digits, operators, separator, decimal (#325)
    vks.add(0x13); vks.add(0x91)    # Pause, Scroll Lock (#325)
    vks.update(range(0x70, 0x88))   # F1-F24
    vks.update(range(0xBA, 0xC1))   # OEM ; = , - . / `
    vks.update(range(0xDB, 0xE0))   # OEM [ \ ] '
    # Never treat the Ctrl trio or Right-Alt as foreign (see docstring).
    vks.discard(0x11); vks.discard(0xA2); vks.discard(0xA3); vks.discard(0xA5)
    return frozenset(vks)


# Module-level so it is built once, not per tick.
_PTT_FOREIGN_VKS = _build_ptt_foreign_vks()


class _FailedRecording(NamedTuple):
    """Immutable record of a failed transcription, retryable via Ctrl+Alt+R (#24).

    Holds just enough to re-transcribe the archived MP3 as a fresh dictation:
    the deterministic archive path, the duration (passed to the file engine),
    and the origin timestamp for log correlation. Immutable so the slot
    can be compared by identity (see _resolve_failed_slot).

    `untranscribed` is False when Ctrl+Alt+R takes a recording that already had
    its verdict (on_retry_last_failed): nothing is lost there, so a failing redo
    must not leave a retry marker behind."""
    archived_mp3_path: str
    duration: float
    origin_timestamp: str
    untranscribed: bool = True


def _describe_construction_failure(error: Exception) -> str:
    """One-line, human-readable reason for a failed transcriber construction (#40)."""
    if isinstance(error, MissingAPIKeyError):
        return f"{error.env_var} missing"
    return f"{type(error).__name__}: {error}"


def _error_provider(transcriber) -> str:
    """Short engine-family token for the FAILED reason line (#159): every Soniox
    variant (live, async upload) collapses to 'Soniox', Groq to 'Groq', Scribe to
    'ElevenLabs' (#343). Names the family that actually produced the failure --
    which can differ from the currently-selected model shown in the footer
    (intentional, #159)."""
    if isinstance(transcriber, ElevenLabsTranscriber):
        return "ElevenLabs"
    return "Groq" if isinstance(transcriber, GroqTranscriber) else "Soniox"


class _LogFileHandler(RotatingFileHandler):
    """The log file. A line that cannot be written is dropped and never disturbs the
    code that logs it (D-036). The base class would report the failure on sys.stderr,
    which StreamToLogger feeds back into this handler: every log call would then raise
    RecursionError into its caller, or hang."""

    def handleError(self, record):
        pass

    def doRollover(self):
        try:
            super().doRollover()
        except OSError:
            pass    # another program holds the file: emit() reopens it, and it grows on


class DroppingQueueHandler(QueueHandler):
    """QueueHandler that drops the newest record when the queue is full instead
    of letting the base emit() fall into handleError(), which writes a traceback
    to the (blockable) console stderr. That keeps the listener thread from ever
    blocking on console I/O even under a cmd Mark-Mode stall (#11). The file
    handler keeps every record regardless.

    prepare() additionally strips the exception/stack payload before the record
    is queued for the console (#117). QueueHandler.prepare() pre-formats every
    record through the handler's default Formatter, which appends the exception
    text and bakes the full traceback into record.msg (the file handler runs
    first and has already cached the rendered trace on exc_text), so the
    console's ConsoleFormatter -- which renders only a HH:MM:SS one-liner and
    never appends exception text -- would print the whole stack trace, styled
    red, burying the FAILED panel. Clearing the payload on a copy keeps the
    console to the one-liner while the independent file handler keeps full
    tracebacks, and leaves the original record intact for any other handler."""
    def enqueue(self, record):
        try:
            self.queue.put_nowait(record)
        except queue.Full:
            pass

    def prepare(self, record):
        record = copy.copy(record)
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        return super().prepare(record)


class ConsoleFormatter(logging.Formatter):
    """Console rendering for the Cockpit design (#109). Records flagged
    raw_console (the pre-composed panels/strips/ticker) pass through verbatim.
    Every other console record becomes a receding dim ``HH:MM:SS  message``
    line: red+bold for errors (red stays error-exclusive), unstyled for
    warnings, dim for info. The FILE log keeps the full LOG_FORMAT (this
    formatter is only on the console handler)."""
    def format(self, record):
        if getattr(record, 'raw_console', False):
            return record.getMessage()
        line = f"{self.formatTime(record, '%H:%M:%S')}  {record.getMessage()}"
        if record.levelno >= logging.ERROR:
            return _style(line, _BOLD, _RED)
        if record.levelno >= logging.WARNING:
            return line
        return _style(line, _DIM)


class _ConsoleGateFilter(logging.Filter):
    """Keeps records flagged file_only off the console queue (#61/#109); the file
    handler on the 'Thoughtborne' root logger records them unchanged. Attached to
    the queue handler, so it governs every Thoughtborne.* child logger too (they
    propagate up) and never touches console_logger records (they carry no flag)."""
    def filter(self, record):
        return not getattr(record, 'file_only', False)


# ===== LOGGING SETUP =====
logger = logging.getLogger('Thoughtborne')
logger.setLevel(logging.DEBUG)

# Formatter for log entries
formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)

# Rotating file handler (rotates at 10MB, keeps 3 backups)
# File gets ALL logs including DEBUG
file_handler = _LogFileHandler(
    LOG_FILE,
    maxBytes=LOG_MAX_BYTES,
    backupCount=LOG_BACKUP_COUNT,
    encoding='utf-8',
    delay=True      # opened by the first line, so a locked log cannot stop the start
)
file_handler.setLevel(logging.DEBUG)  # File: everything
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

# Console output is wrapped behind a QueueHandler so a Windows cmd Mark/Quick-Edit
# selection can never block the hotkey-listener thread (#11). The listener thread
# only enqueues records (non-blocking); a dedicated daemon thread (QueueListener)
# drains the queue and writes to stderr. If cmd blocks the write, only that daemon
# stalls -- the listener and the synchronous file handler are unaffected.
# Order matters: this StreamHandler binds to the *current* sys.stderr (the real cmd
# stderr) and must be constructed BEFORE the StreamToLogger redirect below, or its
# emit() would recurse through the redirected stream.
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)  # Terminal: INFO, WARNING, ERROR only (no DEBUG)
# ConsoleFormatter renders its own dim HH:MM:SS line and never calls super().format(),
# so it takes no fmt/datefmt (the file handler keeps LOG_FORMAT above).
console_handler.setFormatter(ConsoleFormatter())

# Bounded queue: a full queue drops the newest console records (DroppingQueueHandler
# swallows queue.Full instead of routing to handleError) so the listener thread never
# blocks even when the drain stalls. The file handler keeps the complete record either
# way.
_console_log_queue: queue.Queue = queue.Queue(maxsize=LOG_CONSOLE_QUEUE_MAX)
_console_queue_handler = DroppingQueueHandler(_console_log_queue)
_console_queue_handler.setLevel(logging.INFO)  # Filter DEBUG before the queue
_console_queue_handler.addFilter(_ConsoleGateFilter())  # file_only records skip the console (#61/#109)
logger.addHandler(_console_queue_handler)

_console_queue_listener = QueueListener(
    _console_log_queue,
    console_handler,
    respect_handler_level=True,
)
_console_queue_listener.start()

# Console-only surface for the status block (#37): rides the same bounded
# queue as all console logging (#11 -- non-blocking from every thread,
# serialized by the single QueueListener), but never reaches the file log
# (propagate=False keeps it away from the parent's file handler). Per block,
# one DEBUG breadcrumb on the main logger carries the event into the file.
console_logger = logging.getLogger('Thoughtborne.console')
console_logger.setLevel(logging.INFO)
console_logger.propagate = False
console_logger.addHandler(_console_queue_handler)


# ===== STDOUT/STDERR REDIRECT TO LOG =====
class StreamToLogger:
    """
    Redirect stdout/stderr to logger while still showing in console.
    This captures ALL output including print() and external library warnings.
    """
    def __init__(self, logger, log_level=logging.INFO, original_stream=None,
                 prefix=''):
        self.logger = logger
        self.log_level = log_level
        self.original_stream = original_stream
        self.prefix = prefix  # greppable marker per logged line (e.g. "[stderr] ", #39)

    def write(self, buf):
        # Write to original stream (so it still shows in terminal)
        if self.original_stream:
            self.original_stream.write(buf)
            self.original_stream.flush()

        # Also log it
        for line in buf.rstrip().splitlines():
            self.logger.log(self.log_level, self.prefix + line.rstrip())

    def flush(self):
        if self.original_stream:
            self.original_stream.flush()


# Cleanup old log backup files
def cleanup_old_logs(log_file, max_age_days=30):
    """Delete log backup files older than max_age_days"""
    try:
        log_dir = log_file.parent
        log_name = log_file.name

        # Find all backup log files (e.g., thoughtborne.log.1, thoughtborne.log.2, etc.)
        import glob
        import time as time_module

        pattern = str(log_dir / f"{log_name}.*")
        backup_files = glob.glob(pattern)

        now = time_module.time()
        max_age_seconds = max_age_days * 24 * 3600

        deleted_count = 0
        for backup_file in backup_files:
            try:
                file_age = now - os.path.getmtime(backup_file)
                if file_age > max_age_seconds:
                    os.remove(backup_file)
                    deleted_count += 1
                    logger.debug(f"Deleted old log backup: {backup_file}")
            except Exception as e:
                logger.warning(f"Could not delete old log {backup_file}: {e}")

        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} old log backup file(s)")

    except Exception as e:
        logger.warning(f"Error during log cleanup: {e}")


# Redirect stdout and stderr to logger (while keeping console output).
# The redirect logs to a file-only child logger (#39): the raw passthrough to
# the real console is the single visible copy. Logging to the main logger used
# to classify every library stderr write as WARNING, which passed the console
# queue's INFO gate and printed each line a second time, formatted. Severity
# is now INFO with a greppable "[stderr] " prefix instead of the blanket
# WARNING; the file log still records every line.
original_stdout = sys.stdout
original_stderr = sys.stderr
_stdio_logger = logging.getLogger('Thoughtborne.stdio')
_stdio_logger.setLevel(logging.DEBUG)
_stdio_logger.propagate = False
_stdio_logger.addHandler(file_handler)
sys.stdout = StreamToLogger(_stdio_logger, logging.DEBUG, original_stdout)
sys.stderr = StreamToLogger(_stdio_logger, logging.INFO, original_stderr, prefix="[stderr] ")


# ===== STATUS BLOCK STYLING (#37) =====
def _enable_vt_mode() -> bool:
    """Enable ANSI escape processing on the attached console (Windows 10+).

    Returns True when status-block styling may use color/bold; False means
    plain text (redirected output, very old Windows, or no console). Uses
    ctypes SetConsoleMode directly -- no new dependency, no shell spawn."""
    try:
        if not original_stderr.isatty():  # console_handler writes to stderr
            return False
        if os.name != 'nt':
            return True
        import ctypes
        # Private WinDLL instance on purpose (same pattern as the #29
        # diagnostics): never touch the shared ctypes.windll function objects
        # that pyperclip configures.
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        # Full signatures: without restype ctypes assumes c_int and would
        # truncate a 64-bit HANDLE.
        kernel32.GetStdHandle.restype = ctypes.c_void_p  # HANDLE
        kernel32.GetStdHandle.argtypes = (ctypes.c_uint32,)  # DWORD
        kernel32.GetConsoleMode.restype = ctypes.c_int  # BOOL
        kernel32.GetConsoleMode.argtypes = (ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_uint32))
        kernel32.SetConsoleMode.restype = ctypes.c_int  # BOOL
        kernel32.SetConsoleMode.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        handle = kernel32.GetStdHandle(-12)  # STD_ERROR_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if mode.value & ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return True
        return bool(kernel32.SetConsoleMode(
            handle, ctypes.c_uint32(mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)))
    except Exception:
        return False


_ANSI_ENABLED = _enable_vt_mode()

# Process exit codes the launcher (Thoughtborne.bat) reads. 0 = clean exit
# (Ctrl+Alt+4, or the first-run wizard launched); 3 = a pure no-API-key setup
# exit (#53) -- the bat then stays quiet about uv/internet, which a missing key
# has nothing to do with. Any other non-zero code keeps the bat's generic
# dependency hint, where "check uv/your connection" can actually help.
EXIT_NO_API_KEY = 3

# How long a stop hotkey ignores its OWN insert-last-text branch after ending a
# recording (#152): pressing a stop chord fires one hotkey, but a finger that
# lingers on the chord must not read as a second, deliberate press. Per action --
# a different hotkey is never a bounce of this one.
STOP_INSERT_DEBOUNCE_S = 2.0

# A start at the Windows sign-in is often ahead of the Wi-Fi, so a release check that got
# no answer asks one more time after this long (D-037).
RELEASE_CHECK_RETRY_S = 60

# The one deliver mapping behind the five stop paths (#330): what a stop action
# hands start_processing_thread -- and, where it inserts, what its
# insert-last-text branch hands insert_last_transcript -- plus its log notes.
# Keyed by action name and looked up, never iterated (D-019: no surface carries
# an order of its own; the canonical order lives in DEFAULT_HOTKEYS). The
# push-to-talk stop reads these same rows through _PTT_MODE_ACTION, so the
# mapping exists exactly once.
#   kwargs        -- the deliver flags; anything left out falls to the callee's
#                    own default. Callers copy, never mutate. Every key has to
#                    name a real start_processing_thread parameter -- and on an
#                    inserts_later row an insert_last_transcript one too, since
#                    both calls unpack the row.
#   inserts_later -- this action delivers an insert: it gets a release-wait
#                    list, stamps its stop-debounce slot, and re-inserts the last
#                    transcript when pressed outside a recording. False = process
#                    only: none of the three.
#   stop_note / processing_note / insert_note -- the per-action tails of the
#                    three log lines ('' = none).
_STOP_DELIVER = {
    'stop_recording_keyboard': dict(
        kwargs={}, inserts_later=True,
        stop_note='', processing_note='', insert_note=' (keyboard mode)'),
    'stop_recording_clipboard': dict(
        kwargs=dict(use_clipboard=True), inserts_later=True,
        stop_note='clipboard mode', processing_note='clipboard mode',
        insert_note=' (clipboard mode)'),
    # Clipboard AND send_after_insert. This flow used to wait on the modifiers
    # alone; since #152 it waits on its own full combo like the other stop
    # actions, so a still-held key cannot meet the Enter that follows the paste.
    'stop_recording_send': dict(
        kwargs=dict(use_clipboard=True, send_after_insert=True), inserts_later=True,
        stop_note='will send after transcription', processing_note='will send',
        insert_note=' and sending'),
    'stop_recording_no_insert': dict(
        kwargs=dict(use_clipboard=False, auto_insert=False), inserts_later=False,
        stop_note='process only, no auto-insert', processing_note='no auto-insert',
        insert_note=''),
}

# Each push-to-talk insert mode delivers exactly like its hotkey twin (#330);
# only the wait key is PTT's own (see _ptt_insert_kwargs). config validates
# push_to_talk.insert down to these four values; the reader's .get fallback keeps
# the old final 'type' branch for anything that should ever get past it.
_PTT_MODE_ACTION = {'type': 'stop_recording_keyboard',
                    'clipboard': 'stop_recording_clipboard',
                    'send': 'stop_recording_send',
                    'no_insert': 'stop_recording_no_insert'}

# Detach a spawned settings window from the tool's own console so quitting the tool
# (Ctrl+Alt+4) closes its console window immediately even when a settings window is
# still open -- attached, the settings child kept conhost holding the window alive
# until it was closed (#222, carried over from #220). CREATE_NO_WINDOW rather than
# DETACHED_PROCESS (#227): under uv the venv's pythonw.exe is a console-subsystem
# trampoline that respawns the base *console* python.exe, and a trampoline stripped
# of any console (DETACHED_PROCESS) made that respawn allocate a fresh, visible
# console beside the settings window. CREATE_NO_WINDOW detaches just as fully but
# pre-creates a windowless console for the whole chain to inherit, so even a
# console-subsystem interpreter in the chain stays invisible. Windows-only flag;
# getattr(..., 0) is a no-op off-Windows, mirroring thoughtborne_settings.py's
# CREATE_NEW_CONSOLE idiom.
_SETTINGS_DETACH_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# SGR codes for the few _style() call sites left in this module (the dim ticker
# and the console log formatter). The full palette is single-sourced in
# console_ui (#109); the panels/strips style themselves there. Only bold, red,
# and the new dim (the receding technical layer) are still applied here.
from console_ui import BOLD as _BOLD, RED as _RED, DIM as _DIM


def _style(text: str, *codes: str) -> str:
    """Wrap text in ANSI SGR codes; plain passthrough when styling is disabled."""
    if not _ANSI_ENABLED or not codes:
        return text
    return f"\x1b[{';'.join(codes)}m{text}\x1b[0m"


# Clean up old log backups on startup. Deferred to here (past the palette /
# _style / _ANSI_ENABLED above) because ConsoleFormatter.format() now references
# them (#109); if this logged an INFO before they existed the async listener
# thread could format that record and hit a NameError.
cleanup_old_logs(LOG_FILE, max_age_days=30)


# ===== AUDIO CAPTURE-THREAD PRIORITY (#72) =====
def _elevate_capture_thread_priority():
    """Raise the audio capture thread's scheduling priority so it keeps draining
    the mic under CPU load (#72). Windows-only, best-effort, never raises; logs
    one line naming the mechanism that took. Returns an opaque revert token.

    Three cooperating levers, all via ctypes, no admin rights:
      1. MMCSS 'Pro Audio' on THIS thread -- the standard Windows mechanism for
         glitch-free audio; lifts the calling (capture) thread into the audio
         scheduling band.
      2. Fallback SetThreadPriority(TIME_CRITICAL) if MMCSS is unavailable --
         saturates the thread to base priority 15 regardless of process class.
      3. If the whole process sits below Normal (the #72 field finding), lift it
         to ABOVE_NORMAL so the other threads (esp. the live websocket receiver)
         are no longer deprioritised. No-op when already at/above Normal.
    """
    if os.name != 'nt':
        return None

    mmcss_handle = None
    original_class = None
    mechanism = "none"
    detail = ""
    try:
        import ctypes
        # Private WinDLL instances on purpose (same pattern as _enable_vt_mode):
        # never touch the shared ctypes.windll objects other libs configure.
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        # Full signatures: without restype ctypes assumes c_int and would
        # truncate a 64-bit HANDLE.
        kernel32.GetCurrentThread.restype = ctypes.c_void_p   # pseudo-handle
        kernel32.GetCurrentThread.argtypes = ()
        kernel32.SetThreadPriority.restype = ctypes.c_int      # BOOL
        kernel32.SetThreadPriority.argtypes = (ctypes.c_void_p, ctypes.c_int)
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p   # pseudo-handle
        kernel32.GetCurrentProcess.argtypes = ()
        kernel32.GetPriorityClass.restype = ctypes.c_uint32    # DWORD
        kernel32.GetPriorityClass.argtypes = (ctypes.c_void_p,)
        kernel32.SetPriorityClass.restype = ctypes.c_int       # BOOL
        kernel32.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)

        THREAD_PRIORITY_TIME_CRITICAL = 15
        IDLE_PRIORITY_CLASS = 0x00000040
        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000

        # Lever 1: MMCSS 'Pro Audio', in its own guard so a missing avrt.dll
        # (exotic/stripped Windows) still lets the kernel32 fallback run.
        handle = None
        mmcss_err = 0
        try:
            avrt = ctypes.WinDLL('avrt', use_last_error=True)
            avrt.AvSetMmThreadCharacteristicsW.restype = ctypes.c_void_p   # HANDLE
            avrt.AvSetMmThreadCharacteristicsW.argtypes = (
                ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_uint32))
            task_index = ctypes.c_uint32(0)   # in/out, must start at 0
            handle = avrt.AvSetMmThreadCharacteristicsW("Pro Audio",
                                                        ctypes.byref(task_index))
            if not handle:
                mmcss_err = ctypes.get_last_error()
        except OSError as e:
            mmcss_err = getattr(e, "winerror", 0) or -1

        if handle:
            mmcss_handle = handle
            mechanism = "MMCSS 'Pro Audio'"
        else:
            # Lever 2: raise this thread's priority directly.
            if kernel32.SetThreadPriority(kernel32.GetCurrentThread(),
                                          THREAD_PRIORITY_TIME_CRITICAL):
                mechanism = f"TIME_CRITICAL (MMCSS unavailable: err {mmcss_err})"
            else:
                mechanism = (f"none (MMCSS err {mmcss_err}, "
                             f"thread-priority err {ctypes.get_last_error()})")

        # Lever 3: undo a Below-Normal process handicap (#72 field finding). The
        # priority-class constants are NOT ordered by value (NORMAL 0x20 < IDLE
        # 0x40), so gate by explicit membership, never a numeric compare.
        proc = kernel32.GetCurrentProcess()
        current_class = kernel32.GetPriorityClass(proc)
        if current_class in (IDLE_PRIORITY_CLASS, BELOW_NORMAL_PRIORITY_CLASS):
            if kernel32.SetPriorityClass(proc, ABOVE_NORMAL_PRIORITY_CLASS):
                original_class = current_class
                detail = "; process class raised to ABOVE_NORMAL"
            else:
                detail = f"; process-class raise failed (err {ctypes.get_last_error()})"
        # else: already >= Normal -> leave it, nothing to revert.
    except Exception as e:
        # A priority tweak must never endanger the recording it protects.
        logger.warning(f"Capture-thread priority elevation skipped: {e}")
        return (mmcss_handle, original_class)

    logger.info(f"Capture-thread priority: {mechanism}{detail}", extra=FILE_ONLY)
    return (mmcss_handle, original_class)


def _restore_capture_thread_priority(token):
    """Best-effort revert of _elevate_capture_thread_priority (#72). The OS
    reclaims the MMCSS registration and the process class on exit, so this only
    matters for a rare in-process loop restart; it never raises. The thread's own
    TIME_CRITICAL bump is left as-is -- the thread dies right after."""
    if not token:
        return
    mmcss_handle, original_class = token
    if os.name != 'nt':
        return
    try:
        import ctypes
        if mmcss_handle:
            avrt = ctypes.WinDLL('avrt', use_last_error=True)
            avrt.AvRevertMmThreadCharacteristics.restype = ctypes.c_int   # BOOL
            avrt.AvRevertMmThreadCharacteristics.argtypes = (ctypes.c_void_p,)
            avrt.AvRevertMmThreadCharacteristics(mmcss_handle)
        if original_class:
            kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.GetCurrentProcess.argtypes = ()
            kernel32.SetPriorityClass.restype = ctypes.c_int
            kernel32.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), original_class)
    except Exception as e:
        logger.debug(f"Capture-thread priority revert skipped: {e}")


class ThoughtborneApp:
    """Main application class for Thoughtborne"""

    def __init__(self):
        """Initialize the application"""
        # Startup wall is file-only (#61/#109); only the one "starting" line
        # stays as a dim console breadcrumb ahead of the masthead.
        logger.info("=" * 60, extra=FILE_ONLY)
        logger.info("Thoughtborne application starting...")
        logger.info(f"Python Version: {sys.version}", extra=FILE_ONLY)
        logger.info(f"Working directory: {os.getcwd()}", extra=FILE_ONLY)
        logger.info(f"Script directory: {SCRIPT_DIR}", extra=FILE_ONLY)
        # The version a bug report arrives with (#268/#281), in the full precision
        # the masthead has no room for: in a checkout the commit it points
        # at and when it last moved (#297). File-only like the rest of this wall.
        # 'unknown' rather than a dropped line: in a log, "could not be read" is
        # itself the information -- config.VERSION_LOG carries that shape.
        logger.info(f"Thoughtborne version: {VERSION_LOG}", extra=FILE_ONLY)

        # Initialize components
        try:
            self.audio_recorder = AudioRecorder()
            # Startup engine (#193, D-008): an explicit personal_settings
            # 'defaults.api' (#55) outranks the engine remembered from the last
            # switch -- deliberate configuration beats an implicitly
            # recorded preference; the memory fills the gap where nothing is
            # configured. A missing, corrupt, or stale state file reads as None
            # and the normal default chain applies.
            self._state_path = engine_memory.state_path(SCRIPT_DIR)
            # Settings-app restart signal (#202): the recording loop polls this path
            # ~1 Hz and, on sight, runs the same clean shutdown as the exit hotkey.
            self._restart_signal_path = restart_signal.signal_path(SCRIPT_DIR)
            # The #335 hotkey-suspend handshake, two more files beside that one: the
            # settings app writes the request while its capture field arms, the
            # listener thread writes the ACK once the hotkeys are really released.
            self._suspend_request_path = restart_signal.suspend_request_path(SCRIPT_DIR)
            self._suspend_ack_path = restart_signal.suspend_ack_path(SCRIPT_DIR)
            # "A release is posted and no rebuild yet." Only the recording-loop
            # thread reads or writes it, so it needs no lock; False means the
            # hotkeys are ours.
            self._hotkeys_suspended = False
            remembered = engine_memory.read_last_engine(self._state_path, AVAILABLE_APIS)
            self._start_api, self._start_api_source = engine_memory.resolve_startup_engine(
                remembered=remembered,
                configured=DEFAULT_API if DEFAULT_API_IS_EXPLICIT else None,
                builtin_default=DEFAULT_API)
            if self._start_api_source == "memory":
                start_reason = "remembered from the last session"
            elif self._start_api_source == "config":
                start_reason = ("personal_settings defaults.api"
                                + (f"; remembered '{remembered}' not applied"
                                   if remembered and remembered != self._start_api else ""))
            else:
                start_reason = "built-in default; no remembered engine"
            logger.info(f"Startup engine: '{self._start_api}' ({start_reason}, #193)",
                        extra=FILE_ONLY)
            self.current_api, self.transcriber = self._create_startup_transcriber()
            # #200 shop-window: a fully keyless start returns (None, None) and the
            # tool stays open with no transcriber. The hotkey/self-test handlers
            # read this flag to answer a press with the calm keyless panel instead
            # of dereferencing a None transcriber.
            self._keyless = self.transcriber is None
            self.output_manager = OutputManager(on_task_complete_callback=self._on_output_event)
        except Exception as e:
            logger.error(f"Failed to initialize components: {e}", exc_info=True)
            print(f"ERROR: Initialization error: {e}")
            print("Press Enter to exit...")
            input()
            sys.exit(1)

        # State management
        self.active_threads: List[threading.Thread] = []
        self.processing_counter = 0
        self.processing_lock = threading.Lock()

        # One debounce slot per stop action (#152): action name -> time.time() of
        # its last stop. Read time-based, so nothing has to clear it; written and
        # read only on the hotkey listener thread (a mis-trigger correction calls
        # the same handlers there).
        self._stop_insert_debounce = {}

        # Timestamp counter for unique IDs
        self.timestamp_counter = 0
        self.timestamp_lock = threading.Lock()

        # Control flag for main loop
        self.running = True

        # Recording loop thread
        self.recording_thread = None
        # Liveness tick for the wedge guard (#128): recording_loop_thread stamps
        # this monotonic timestamp every iteration; on_start_recording treats a
        # stale tick as a wedged loop (is_alive() but pinned in a native audio
        # call) and refuses to start a silent recording. Seeded now so the guard
        # never reads an unset attribute before the loop's first tick.
        self._recording_loop_last_tick = time.monotonic()

        # The live session of the running recording, if it has one
        self._active_live_transcriber = None

        # Fallback transcriber for empty Soniox Live transcripts (Issue #1).
        # Lazy singleton so we don't pay the env-var probe cost when the
        # fallback never fires. The init lock guards the "check + create + assign"
        # race that opens when several Class-B disconnects hit at once: without
        # it, three concurrent worker threads could each construct a new
        # transcriber, of which only one wins the slot. The lock protects
        # creation only; the transcriber.transcribe() calls themselves are
        # thread-safe (the async engine opens its own httpx client per call) and
        # run outside the lock.
        self._fallback_async: Optional[SonioxAsyncTranscriber] = None
        self._fallback_init_lock = threading.Lock()

        # Retry slot (Issue #24): a single reference to the most recent recording
        # whose transcription failed inside the software, so Ctrl+Alt+R can
        # re-transcribe its archived MP3. Written from worker threads at the two
        # failure sites in process_recording_thread / retry_recording_thread,
        # read from the listener thread in on_retry_last_failed. Held in memory
        # only (no persistence across restarts). The lock guards a single
        # reference swap; never held across transcribe work.
        self._last_failed: Optional[_FailedRecording] = None
        self._last_failed_lock = threading.Lock()
        # (timestamp, duration) of the recording last handed to a worker, by a
        # dictation or by a retry: what Ctrl+Alt+R takes when nothing failed is
        # waiting. Set at launch, not on completion, so parallel dictations that
        # finish out of order cannot swap it. This session only.
        self._last_recording: Optional[Tuple[str, float]] = None

        # Exit-salvage state (#49 layer 1): flag + lock make the salvage
        # idempotent across its callers -- the exit hotkey on the listener
        # thread and cleanup() on the main thread (Ctrl+C / Ctrl+Break) can
        # both fire for one shutdown.
        self._salvage_done = False
        self._salvage_lock = threading.Lock()

        # Hotkey manager (initialized in _register_hotkeys)
        self.hotkey_manager = None

        # Push-to-talk (#66): opt-in, DEFAULT OFF. The detector is a pure state
        # machine fed a Win32 keyboard snapshot from the recording loop thread;
        # _ptt_owns_recording records that the CURRENT recording was started by
        # PTT (vs Ctrl+Alt+W). Trigger release is the normal stop; any other door
        # (a stop hotkey, cancel, device loss) ends the recording too, and the
        # next _ptt_tick then lets go -- ownership cleared, detector reset (#250).
        # While disabled (_ptt is None) the running app never calls into any
        # PTT code, which is the stability guarantee: shipping the feature cannot
        # change the existing flow for anyone who has not opted in.
        self._ptt = None                  # PttDetector when enabled, else None
        # No lock guards the recording state across the two start paths, and none
        # is needed. The detector reaches START only on a BARE trigger (no
        # blocker, no foreign key) -- and every bindable hotkey KEY is in the
        # foreign set (each token of hotkey_parse.VK_MAP, pause included, #325),
        # so at the instant any start combo is physically down -- the shipped
        # Ctrl+Alt+W chord or a bare D-029 toggle key alike -- the gesture is
        # vetoed. The two start paths are thus mutually exclusive by the gesture
        # rules, not merely by timing. Beyond that: PTT lives solely on the
        # recording-loop thread (serializes against itself), starts only when not
        # is_recording, stops only a recording it owns, resets to inert every tick
        # a non-owned recording is active, and both start/stop re-check is_recording.
        # True from PTT start until the tick after the recording ends -- its own
        # stop or any other door (#250).
        self._ptt_owns_recording = False
        self._ptt_trigger_vk = PTT_TRIGGER_VK
        self._ptt_insert = PTT_INSERT
        # Per-instance foreign-key set: the base curated set minus the active
        # trigger VK, so a bare trigger press never reads as its own foreign key
        # (load-bearing when the trigger is Left-Alt, which is in the base set).
        self._ptt_foreign_vks = _PTT_FOREIGN_VKS - {PTT_TRIGGER_VK}
        if PTT_ENABLED:
            self._ptt = PttDetector(PTT_TAP_WINDOW_S, PTT_MIN_HOLD_S, PTT_RELEASE_TAIL_S)
            logger.info(
                f"Push-to-talk ENABLED (#66): trigger_vk=0x{PTT_TRIGGER_VK:02X}, "
                f"insert={PTT_INSERT}, tap_window={PTT_TAP_WINDOW_S}s, "
                f"min_hold={PTT_MIN_HOLD_S}s, release_tail={PTT_RELEASE_TAIL_S}s")

        # "default engine", not "API in force": this names the CONFIGURED default
        # and where it comes from, while the "Startup engine" line above names what
        # this start actually opens on. The two differ whenever a remembered engine
        # applies (#193), and the old "Default API=" wording read like a
        # contradiction of the line above it (#327).
        logger.info(f"Configuration: default engine={DEFAULT_API} "
                    f"({'defaults.api pin' if DEFAULT_API_IS_EXPLICIT else 'built-in'}), "
                    f"Max parallel={MAX_PARALLEL_TRANSCRIPTIONS}",
                    extra=FILE_ONLY)
        logger.info(f"Current transcriber: "
                    f"{self.transcriber.get_name() if self.transcriber else 'none (keyless shop-window, #200)'}",
                    extra=FILE_ONLY)
        logger.info("Application initialized successfully", extra=FILE_ONLY)

    def get_unique_timestamp(self) -> str:
        """Generate a unique timestamp with counter"""
        with self.timestamp_lock:
            self.timestamp_counter += 1
            return f"{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}_{self.timestamp_counter:03d}"

    def _record_failed_slot(self, timestamp: str, duration: float):
        """Mark a recording as the most recent failed transcription (Issue #24).

        Called from worker threads at the two failure sites. Reconstructs the
        deterministic archive path (audio_handler.save_recording writes
        ARCHIVE_FOLDER / voice_<ts>.mp3) and stores it in the retry slot --
        newest failure wins. Skips when the archive is missing: an exception
        before save_recording leaves nothing to retry, so do not park an
        unretryable pointer. Also drops a persistent .needsretry marker (#114)
        so the slot survives restarts, best-effort after the in-memory arm. On
        process_recording_thread's failure paths that marker usually exists
        already -- written before transcribing (#259) -- and this re-writes the
        same name harmlessly; the device-loss salvage has no earlier write and
        relies on this one."""
        archived_mp3 = ARCHIVE_FOLDER / f"voice_{timestamp}.mp3"
        if not archived_mp3.exists():
            logger.warning(f"Not arming retry slot -- archive missing for {timestamp}: {archived_mp3}")
            return
        rec = _FailedRecording(
            archived_mp3_path=str(archived_mp3),
            duration=duration,
            origin_timestamp=timestamp,
        )
        with self._last_failed_lock:
            self._last_failed = rec
        logger.info(f"Retry slot armed: failed recording from {timestamp} "
                    f"({self._show('retry_last_failed')} to retry)",
                    extra=FILE_ONLY)
        # Persist for cross-restart retry (#114): the in-memory arm above is the
        # critical path; this marker is a best-effort add after it, so a marker
        # failure never affects the current session's retry. Written outside
        # _last_failed_lock (the lock guards only the reference swap).
        write_retry_marker(archived_mp3, duration)

    def _resolve_failed_slot(self, rec: '_FailedRecording'):
        """Clear the retry slot after a successful retry of rec (Issue #24).

        Identity check: only clear if the slot still points at the recording we
        just retried. A different recording may have failed and overwritten the
        slot while this (long) retry ran -- that newer failure must survive."""
        with self._last_failed_lock:
            if self._last_failed is rec:
                self._last_failed = None

    def process_recording_thread(self, frames: List[bytes], duration: float,
                                sequence_number: int, timestamp: str,
                                use_clipboard: bool = False, auto_insert: bool = True,
                                send_after_insert: bool = False, wait_for_keys: List[str] = None,
                                transcriber=None, sidecar=None):
        """Process a recording in a separate thread"""
        thread_name = threading.current_thread().name

        # Without a handover: the selected engine
        if transcriber is None:
            transcriber = self.transcriber

        # Increment processing counter
        with self.processing_lock:
            self.processing_counter += 1
            current_count = self.processing_counter

        logger.info(f"[{thread_name}] Starting processing for sequence {sequence_number} with {transcriber.get_name()} (active: {current_count})", extra=FILE_ONLY)

        # Create task
        task = TranscriptionTask(
            sequence_number=sequence_number,
            timestamp=timestamp,
            use_clipboard=use_clipboard,
            auto_insert=auto_insert,
            send_after_insert=send_after_insert,
            wait_for_key_release=(wait_for_keys is not None),
            trigger_keys=wait_for_keys
        )

        try:
            # Save recording
            wav_path, mp3_path = self.audio_recorder.save_recording(frames, timestamp)
            # The archive copy exists now (save_recording writes it as
            # voice_<ts>.mp3; mp3_path is only the temp file the engines read).
            # Arm the next start's retry offer BEFORE the crash-safety sidecar
            # goes (#259): until a transcript comes back, this recording has a
            # marker, so a process that ends while the engine is still working --
            # exit hotkey, settings restart, Ctrl+C, crash, kill -- leaves it
            # retryable instead of lost. Marker first, sidecar second, so there is
            # no moment with neither (the order _salvage_active_recording uses).
            # Nothing reads markers within a session -- only a start does -- so
            # this arms no in-session retry and an in-flight dictation can never
            # be retried on top of itself. Best-effort and never raises; a failed
            # write costs this one dictation the net and nothing else, so its
            # result is deliberately not checked.
            archived_mp3 = ARCHIVE_FOLDER / f"voice_{timestamp}.mp3"
            write_retry_marker(archived_mp3, duration)
            # The sidecar has done its job (#49). It goes even if the marker
            # write failed -- unlike in _salvage_active_recording: kept here, it
            # would revive a recording that is usually transcribed by then as a
            # _recovered duplicate on the next start. On the exception path below
            # it is deliberately NOT discarded, so the next start recovers what
            # this save lost.
            if sidecar is not None:
                sidecar.discard()
            self._ticker(f"[Seq: {sequence_number}] Audio saved and archived")

            # Transcribe with the fixed transcriber, and resolve the engine that
            # actually produced the text (#62). Every slot's engine is statically
            # known from its type now, so it maps straight through engine_code.
            self._ticker(f"[Seq: {sequence_number}] Transcribing with {transcriber.get_name()}...")
            # #138: every engine reports through the error sink, so a clean-
            # but-empty run is told apart from a transport/API outage on every
            # slot (not just Soniox Live).
            error_tag = _ErrorTag()
            transcript = transcriber.transcribe(mp3_path, duration, error_sink=error_tag)
            engine = engine_code(transcriber)
            transcript = transcript.rstrip('\n')

            in_session_any_error = error_tag.errored
            in_session_reason = error_tag.reason

            # Issue #1: empty live transcript -> file-based fallback on the
            # already-archived MP3. Restricted to SonioxLiveTranscriber: empty
            # results from the async upload slot or Groq already mean the
            # file-based path was tried and failed, so a second pass would not
            # help. Runs before cleanup_temp_files so mp3_path still exists. Its
            # aggregate signal supersedes Live's own sink on the empty path.
            if not transcript and isinstance(transcriber, SonioxLiveTranscriber):
                transcript, fallback_engine, in_session_any_error, in_session_reason = \
                    self._run_empty_transcript_fallback(
                        mp3_path=mp3_path,
                        duration=duration,
                        sequence_number=sequence_number,
                        thread_name=thread_name,
                    )
                if transcript:
                    engine = fallback_engine

            # #138 (generalizing #133): a clean-but-empty run on ANY selected
            # engine is the honest "no speech" verdict -- the engine ran end to
            # end with no transport/API error and found zero chars (single-engine,
            # no cross-checking). An errored run stays the conservative FAILED +
            # retryable path, now carrying the reason for #159. For Soniox Live
            # this is bit-identical to before: its file-fallback chain still
            # supplies in_session_any_error, and isinstance(...) was always True
            # on that path.
            no_speech_verdict = not in_session_any_error

            # Save transcript, then tag the archived recording with the same
            # engine token so the audio<->transcript pair shows the engine (#62).
            if transcript:
                transcriber.save_transcript(transcript, timestamp, engine=engine)
                # The text is in hand and goes to the output either way, so the
                # retry offer armed above is retired here (#259) -- whatever
                # save_transcript returned. delete_retry_marker matches on the
                # pre-tag stem archived_mp3 holds, so it would hit after the tag
                # below too; it simply goes first. Only this recording's
                # own marker: no delete_superseded_retry_markers here, or a
                # successful dictation would drop the offer of an older, genuinely
                # failed one.
                delete_retry_marker(archived_mp3)
                self.audio_recorder.tag_archive_with_engine(timestamp, engine)
                self.output_manager.update_last_transcript(transcript, sequence_number)

                # Update task
                task.transcript = transcript
                task.is_complete = True
                task.use_clipboard = use_clipboard

                logger.info(f"[{thread_name}] Transcription for sequence {sequence_number} ready", extra=FILE_ONLY)
                self._ticker(f"[Seq: {sequence_number}] Transcription completed, waiting for output...")
            elif no_speech_verdict:
                # A clean-but-empty run on the selected engine (#138, generalizing
                # #133): no transport/API error, zero chars -- the recording held no
                # speech. A retry cannot help, so a genuinely silent dictation leaves
                # NO marker behind (killing #134's nag at the root): the one armed
                # before transcribing (#259) is retired here. Say so honestly (the
                # calm 'no speech' panel) and arm no retry.
                delete_retry_marker(archived_mp3)
                logger.info(f"[{thread_name}] No speech in sequence {sequence_number} "
                            f"-- honest verdict, no retry marker", extra=FILE_ONLY)
                task.no_speech = True
                task.is_complete = True
            else:
                # Empty AND the engine flagged a transport/API error (#138: every
                # slot reports through the error sink now, so this is the errored path
                # on any engine -- a clean-but-empty run took the no-speech branch
                # above). Stay conservative -- the error task drives the FAILED panel
                # via the OutputManager (#109) and arms the retry slot + persistent
                # marker (#114/#24), so a switch-and-retry can route around an outage,
                # exactly as before #133.
                logger.warning(f"[{thread_name}] Empty transcription for sequence {sequence_number} "
                               f"-- staying retryable", extra=FILE_ONLY)
                task.is_error = True
                task.error_reason = in_session_reason  # #159 renders it on the FAILED panel
                task.error_provider = _error_provider(transcriber)
                # #159: reaching FAILED as Soniox Live means the empty live lane ran
                # the async file chain and it too came back empty with >=1 errored
                # stage -- the "came back empty" case, shown over the bare category.
                # A non-live engine's own error keeps its category.
                # Auth and no-credit are the exceptions: a rejected key and an empty
                # balance are both conclusive verdicts (a blind retry can't help until
                # each is fixed), so they keep their own guidance rather than the "came
                # back empty" line's generic retry/wait/switch step -- the flag must
                # match its own name (#179 extends the auth carve-out to no-credit).
                task.error_inconclusive = (isinstance(transcriber, SonioxLiveTranscriber)
                                           and in_session_reason not in ("auth", "no-credit"))
                task.is_complete = True
                self._record_failed_slot(timestamp, duration)

            # Add to output queue
            self.output_manager.add_task(task)

            # Cleanup temp files
            self.audio_recorder.cleanup_temp_files(wav_path, mp3_path)

        except Exception as e:
            logger.error(f"[{thread_name}] Error processing sequence {sequence_number}: {e}", exc_info=True)
            # console shows the dim red ERROR log line; the FAILED panel follows

            # Mark task as error
            task.is_error = True
            task.is_complete = True
            self._record_failed_slot(timestamp, duration)
            self.output_manager.add_task(task)

        finally:
            # Decrement processing counter
            with self.processing_lock:
                self.processing_counter -= 1
                current_count = self.processing_counter
            logger.info(f"[{thread_name}] Processing for sequence {sequence_number} finished (active: {current_count})", extra=FILE_ONLY)

    def start_processing_thread(self, frames: List[bytes], duration: float,
                               use_clipboard: bool = False, auto_insert: bool = True,
                               send_after_insert: bool = False, wait_for_keys: List[str] = None,
                               transcriber_override=None, sidecar=None) -> bool:
        """
        Start a new processing thread

        Args:
            frames: Audio frames
            duration: Recording duration
            use_clipboard: Use clipboard for insertion (vs keyboard typing)
            auto_insert: Automatically insert text after transcription (False = save for later)
            send_after_insert: Press Enter after inserting (for sending messages)
            transcriber_override: Use this transcriber instead of self.transcriber
                                  (needed for live transcribers that hold session state)
            sidecar: SidecarHandle of this recording's crash-safety file (#49);
                     the worker discards it once the archive MP3 exists. On a
                     False return (parallel limit reached) the handle stays
                     undiscarded on purpose -- the .partial is then the only
                     surviving copy and the next start recovers it.
        """
        # Clean up finished threads
        self.active_threads = [t for t in self.active_threads if t.is_alive()]

        # Check limit
        if len(self.active_threads) >= MAX_PARALLEL_TRANSCRIPTIONS:
            logger.warning(f"Maximum parallel transcriptions reached ({MAX_PARALLEL_TRANSCRIPTIONS}) -- please wait")
            return False

        # Get sequence number and timestamp
        sequence_number = self.output_manager.get_next_sequence_number()
        timestamp = self.get_unique_timestamp()

        # Use override transcriber (e.g. live transcriber with active session) or current
        transcriber = transcriber_override if transcriber_override is not None else self.transcriber

        # Start new thread with the selected transcriber
        thread = threading.Thread(
            target=self.process_recording_thread,
            args=(frames, duration, sequence_number, timestamp, use_clipboard, auto_insert, send_after_insert, wait_for_keys, transcriber, sidecar),
            name=f"Transcription-{sequence_number}-{datetime.datetime.now().strftime('%H%M%S%f')}"
        )
        thread.daemon = True
        thread.start()
        self.active_threads.append(thread)
        self._last_recording = (timestamp, duration)

        logger.info(f"New processing thread started: {thread.name} (Seq: {sequence_number}) using {transcriber.get_name()}",
                    extra=FILE_ONLY)
        return True

    def _run_empty_transcript_fallback(self, mp3_path: str, duration: float,
                                       sequence_number: int, thread_name: str) -> Tuple[str, str, bool, Optional[str]]:
        """Fall back to the file-based Soniox async API when SonioxLive returned empty.

        Triggered from process_recording_thread when SonioxLiveTranscriber yields
        an empty transcript -- typically a Class-B failure: the WebSocket was
        closed by the server (e.g. 1011 keepalive ping timeout under sustained
        TCP backpressure) before the stop hotkey, so the live transcript is
        empty even though the MP3 is fully archived. Issue #1.

        A single file stage runs for every recording: SonioxAsyncTranscriber
        (async polling, ~3-12 s), re-transcribing the archived MP3. Since #212
        removed the legacy sync path there is no duration-gated lane left --
        short and long recordings take the identical single async stage.

        The fallback transcriber is lazily instantiated on first use and cached
        as a singleton on the app instance. The fallback is not interruptible:
        Ctrl+Alt+X is a no-op here because audio recording has already stopped.

        Args:
            mp3_path: Path to the (still-existing) temp MP3.
            duration: Recording duration in seconds.
            sequence_number: For console / log correlation.
            thread_name: For log correlation.

        Returns:
            (transcript, engine, any_error, reason) -- the transcript plus the
            token of the engine that produced it (ENGINE_TOKENS["soniox_async"],
            #62), plus two fields meaningful only when the transcript is empty:
            any_error is True when the async stage failed with a transport/API
            error, and False when it came back clean-but-empty; reason is the
            coarse category of that error (#138), or None on a clean empty. The
            caller uses any_error to tell a real outage (keep the retry marker)
            from a genuinely silent recording ("no speech", a final verdict --
            #133), and reason to name the outage on the FAILED panel (#159). On
            success both are None/ignored; ("", "", False, None) is a clean
            empty, ("", "", True, "no-connection") an outage.
        """
        # Technical engine label stays in the file log (file-only, unchanged);
        # the console gets one calm dim ticker line (#109). Emitted before the
        # attempt so it shows even if the lazy init below raises.
        logger.info(
            f"[{thread_name}] Empty live transcript for sequence {sequence_number} "
            f"(duration: {duration:.1f}s) -- falling back to Soniox async",
            extra=FILE_ONLY
        )
        self._ticker(f"[Seq: {sequence_number}] Live came back empty -- "
                     f"retrying from the saved audio file...")

        # any_error / error_reason carry the async stage's outage signal (#138);
        # both only matter when the final transcript is empty (#133/#159).
        transcript, errored, stage_reason = self._try_fallback(
            mp3_path=mp3_path,
            duration=duration,
            sequence_number=sequence_number,
            thread_name=thread_name,
        )
        any_error = errored
        error_reason = (stage_reason or "service-error") if errored else None

        if not transcript:
            # The file stage also returned nothing on top of the empty Live
            # result (Live + async both empty / failed).
            logger.error(
                f"[{thread_name}] All fallbacks exhausted for sequence "
                f"{sequence_number} (Live + async all empty / failed)",
                extra=FILE_ONLY
            )
            self._ticker(f"[Seq: {sequence_number}] All fallbacks exhausted "
                         f"(live + file engine failed)", error=True)

        return (transcript, (ENGINE_TOKENS["soniox_async"] if transcript else ""),
                any_error, (error_reason if not transcript else None))

    def _soniox_file_transcriber(self) -> SonioxAsyncTranscriber:
        """The one cached Soniox file transcriber, built on first use under the
        init lock. Two callers: the empty-live fallback (_try_fallback) and the
        stop of a recording without a live session (_stop_prologue, D-038). Raises
        whatever the constructor raises (a missing key); each caller handles
        that in its own way."""
        with self._fallback_init_lock:
            if self._fallback_async is None:
                self._fallback_async = SonioxAsyncTranscriber()
                logger.info("Soniox async fallback transcriber initialized", extra=FILE_ONLY)
            return self._fallback_async

    def _try_fallback(self, mp3_path: str, duration: float,
                      sequence_number: int, thread_name: str) -> Tuple[str, bool, Optional[str]]:
        """Run the async fallback transcriber attempt. Helper for _run_empty_transcript_fallback.

        Lazily instantiates the async transcriber under the init lock, then runs
        the transcription call outside the lock so parallel fallbacks don't
        serialize on the network call. Any exception is caught and logged -- this
        method always returns, never raises.

        Args:
            mp3_path: Path to the temp MP3.
            duration: Recording duration in seconds.
            sequence_number: For console / log correlation.
            thread_name: For log correlation.

        Returns:
            (transcript, errored, reason). transcript is "" when this attempt
            failed or returned empty. errored is True only for a real transport/
            API failure (a failure the async stage reported through its error
            sink, or any raised exception -- #141) -- the signal #133 needs to
            tell "engine ran clean and found no speech" (errored=False, a final
            verdict) apart from "the engine could not be reached" (errored=True,
            keep the retry marker). reason is the coarse category of that failure
            (#138: auth / no-connection / rate-limited / service-error), or None
            when errored is False or the sink left it unset. A clean empty result
            reports (…, False, None).
        """
        label = "Soniox async"

        try:
            fallback = self._soniox_file_transcriber()

            start = time.time()
            # The async engine swallows its transport/API errors and returns ""
            # (its slot contract); the sink is how a real outage still reaches
            # the chain's any_error aggregation instead of masquerading as a
            # clean empty (#141), now with the coarse reason for #159 (#138).
            error_tag = _ErrorTag()
            transcript = fallback.transcribe(
                mp3_path, duration, error_sink=error_tag).rstrip('\n')
            errored = error_tag.errored
            reason = error_tag.reason
            elapsed = time.time() - start

            if transcript:
                logger.info(
                    f"[{thread_name}] Fallback ({label}) succeeded for "
                    f"sequence {sequence_number} in {elapsed:.2f}s "
                    f"({len(transcript)} chars)",
                    extra=FILE_ONLY
                )
                self._ticker(f"[Seq: {sequence_number}] File engine succeeded "
                             f"({elapsed:.1f}s, {len(transcript)} chars)")
            else:
                # The per-stage empty note (with its technical engine label) stays
                # file-only; the higher-level ticker narrates the cascade (#109).
                logger.warning(
                    f"[{thread_name}] Fallback ({label}) returned empty for "
                    f"sequence {sequence_number} after {elapsed:.2f}s",
                    extra=FILE_ONLY
                )

            # A clean run stays (…, False, None); a real outage and its category
            # reach the chain through the sink (#141/#138).
            return transcript, errored, reason

        except Exception as e:
            # The async stage swallows its own transport errors, so a raised
            # exception here is a lazy-init failure (e.g. MissingAPIKeyError) or
            # an unexpected bug. Keep the marker (D-001 conservative side).
            logger.error(
                f"[{thread_name}] Fallback ({label}) raised for "
                f"sequence {sequence_number}: {_one_line_error(e)}",
                exc_info=True
            )
            return "", True, _httpx_exc_reason(e)

    def handle_test_transcription(self):
        """Handle test transcription request"""
        if self._keyless:
            self._notify_keyless()   # #200 shop-window: no engine to test yet
            return
        # Try WAV first, then MP3
        test_file = SCRIPT_DIR / "test_audio.wav"
        if not test_file.exists():
            test_file = SCRIPT_DIR / "test_audio.mp3"

        logger.info("TEST MODE activated")

        if test_file.exists():
            logger.info(f"Testing with file: {test_file}")

            # Test transcription
            result = self.transcriber.test_transcription(str(test_file))

            if result:
                self.output_manager.update_last_transcript(result)
                logger.info(f"Test transcription successful ({len(result)} chars)")

                # Add to output queue with negative sequence number
                test_task = TranscriptionTask(
                    sequence_number=self.output_manager.get_next_immediate_sequence_number(),
                    timestamp=self.get_unique_timestamp() + "_TEST",
                    transcript=result,
                    is_complete=True
                )
                self.output_manager.add_task(test_task)

                logger.info("Test text will be inserted...")
            else:
                logger.warning("Test: no transcription received")
                # No task exists on this path, so the OutputManager funnel never
                # sees it -- emit the failure panel directly (#109). Runs on the
                # listener thread: _emit_block only enqueues (#11).
                settings_key = self._show('open_settings')
                self._emit_block(
                    'self-test-failed',
                    lambda ansi: console_ui.render_selftest_failed(
                        "self-test failed -- no transcription received",
                        (f"check your API key in Settings ({settings_key}),",
                         f"then see {LOG_FILE.name} for details"),
                        ansi=ansi))

            logger.info("Test completed")
        else:
            logger.error(f"Test file not found: {test_file}")
            logger.error("Place a file named 'test_audio.wav' or 'test_audio.mp3' in the script directory.")
            self._emit_block(
                'self-test-failed',
                lambda ansi: console_ui.render_selftest_failed(
                    "self-test failed -- no test audio file found",
                    ("place test_audio.wav or test_audio.mp3",
                     "in the project folder, then retry"),
                    ansi=ansi))

    def _create_startup_transcriber(self):
        """Construct the startup transcriber, falling through the carousel (#40).

        Tries the resolved startup engine first (#193: the configured or
        remembered one, else DEFAULT_API), then the remaining AVAILABLE_APIS
        entries in carousel order. Returns (api_name, transcriber) on success.
        When every attempt failed for a MISSING key (a true keyless start),
        returns (None, None) and stays open as a first-run shop window (#200):
        the caller runs keyless, its greyed masthead carrying a yellow "enter a
        key in Settings" line. A genuine non-key construction error still prints
        the SETUP-NEEDED block and exits. API keys are read once at import
        (config.py), so a restart after editing .env is required either way. Runs
        on the main thread before hotkeys exist, so print() is safe.
        """
        start_api = self._start_api
        # The rotation lives in engine_memory so the shipped order is what the
        # off-Windows test exercises, including its unknown-start branch (a
        # hand-edited config.DEFAULT_API; a remembered engine is whitelist-
        # validated on read).
        candidates = engine_memory.carousel_from(start_api, AVAILABLE_APIS)

        failures = []  # (api_name, exception) in attempt order
        for api_name in candidates:
            try:
                transcriber = create_transcriber(api_name)
            except Exception as e:
                failures.append((api_name, e))
                # Slot-IDs stay file-only (#44/#109): the greyed lineup rows on the
                # masthead and cockpit are the on-screen signal of a fallback or an
                # all-keyless start (#200); these slot ids stay a file-only
                # breadcrumb for debugging. The SETUP-NEEDED panel is now reserved
                # for a genuine non-key construction error.
                logger.warning(f"Skipped {api_name} ({_describe_construction_failure(e)})",
                               extra=FILE_ONLY)
                logger.debug(f"Construction failed for {api_name}: {e}", exc_info=True)
                continue

            if api_name != start_api:
                # Fell through to a later carousel engine because the resolved one
                # was keyless. The greyed masthead row is now the on-screen signal
                # (#200); this stays a file-only breadcrumb for debugging. Name what
                # the user expected to start on -- saying "default" for a remembered
                # start would claim the default was tried when it never was (#193).
                missing = sorted({err.env_var for _, err in failures
                                  if isinstance(err, MissingAPIKeyError)})
                intent = "last used" if self._start_api_source == "memory" else "default"
                reason = (f"{' / '.join(missing)} missing" if missing
                          else f"{intent} API '{start_api}' unavailable")
                logger.warning(f"{reason} -> started on {api_name} ({intent}: {start_api})",
                               extra=FILE_ONLY)
            return api_name, transcriber

        # First-run shop window (#200/#163): a true no-key start -- every attempt
        # failed for a MISSING key, not a genuine construction error -- stays open
        # so a newcomer can see the tool before signing up anywhere. The settings
        # wizard is still auto-launched; the tool simply stays behind it, keyless
        # (transcriber None). Staying open no longer gates on the launch taking:
        # even if it fails, the masthead's greyed rows + yellow "enter a key in
        # Settings" line still point the way, and the hotkey handlers answer a
        # press with a calm keyless panel instead of crashing on a None transcriber.
        all_missing_key = bool(failures) and all(
            isinstance(err, MissingAPIKeyError) for _, err in failures)
        if all_missing_key:
            self._launch_first_run_settings()   # best-effort; staying open no longer needs it
            logger.info("No API key found -- shop-window mode (#200); launched the "
                        "first-run settings app (#144)", extra=FILE_ONLY)
            print("No API key yet -- opening Thoughtborne Setup; the tool stays open.")
            return None, None

        # A genuine non-key construction error keeps its semantics: the SETUP-NEEDED
        # panel, the input() wait, then exit. Only reachable now for a non-key
        # failure (the keyless case returned above), so this is a plain sys.exit(1);
        # the #53 EXIT_NO_API_KEY code and the Thoughtborne.bat RC-3 branch stay
        # defined but unused (harmless, no launcher churn).
        self._print_no_api_error_block(failures)
        print("Press Enter to exit...")
        input()
        sys.exit(1)

    @staticmethod
    def _launch_settings_app(*extra_args) -> bool:
        """Spawn the settings app detached from the tool's own console
        (#144/#164/#222). Prefers pythonw (no stray console beside the window) and
        never raises -- a False return lets the caller fall back. The app is pure
        stdlib, so the interpreter running Thoughtborne can run it directly.
        extra_args selects the mode: '--first-run' forces the wizard (the
        keyless-start hook, #163); no args opens the normal settings dialog when a
        key is stored (the Ctrl+Alt+G hotkey, #164).

        The child is launched with CREATE_NO_WINDOW (see _SETTINGS_DETACH_FLAGS,
        #222/#227) and its stdio redirected to DEVNULL so it holds nothing of the
        tool's console: without the detach the settings child stayed attached to
        that console and kept conhost holding the window open past the tool's own
        exit (#222, carried over from #220). Both the flag and DEVNULL are no-ops
        off-Windows."""
        settings_script = SCRIPT_DIR / "thoughtborne_settings.py"
        if not settings_script.exists():
            return False
        # Prefer a genuinely windowless (GUI-subsystem) interpreter. Under uv the
        # venv's own pythonw.exe is not one -- it is a console-subsystem trampoline
        # for the base *console* python.exe (#227) -- so the base install's real
        # pythonw.exe (sys._base_executable's sibling) comes first; the app is pure
        # stdlib, so running it outside the venv loses nothing. The venv name stays
        # as a fallback for layouts without a reachable base, and CREATE_NO_WINDOW
        # keeps even a console-subsystem fallback window-free.
        exe = Path(sys.executable)
        base = Path(getattr(sys, "_base_executable", None) or exe)
        interpreter = sys.executable
        for candidate in (base.with_name("pythonw.exe"), exe.with_name("pythonw.exe")):
            if candidate.exists():
                interpreter = str(candidate)
                break
        # Pass a wall-clock spawn stamp so the app can measure the otherwise
        # invisible process-creation + interpreter/venv cold start (#195). A plain
        # env var, comparable across processes (time.time); the app drops it silently
        # when absent (the .bat / double-click path never sets it).
        env = {**os.environ, "THOUGHTBORNE_SPAWN_TS": repr(time.time())}
        try:
            subprocess.Popen([interpreter, str(settings_script), *extra_args],
                             cwd=str(SCRIPT_DIR), env=env,
                             creationflags=_SETTINGS_DETACH_FLAGS,
                             stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
            return True
        except Exception as e:
            logger.debug(f"Could not launch the settings app: {e}")
            return False

    @staticmethod
    def _launch_first_run_settings() -> bool:
        """First-run wizard spawn (#144/#163), the keyless-start hook -- a thin
        wrapper over _launch_settings_app with the --first-run flag."""
        return ThoughtborneApp._launch_settings_app("--first-run")

    @staticmethod
    def _print_no_api_error_block(failures):
        """Actionable SETUP-NEEDED panel when no transcription API is
        constructible (#40/#109). Printed, not queued: it runs on the main
        thread before any thread starts, and the 'Press Enter to exit' prompt
        below must appear strictly after it (queue ordering could not guarantee
        that against the input() prompt)."""
        missing = {}   # env var -> [slot ids]
        other = []     # (slot id, reason) for non-key construction failures
        for api_name, error in failures:
            if isinstance(error, MissingAPIKeyError):
                missing.setdefault(error.env_var, []).append(api_name)
            else:
                other.append((api_name, f"{type(error).__name__}: {error}"))

        logger.error("No transcription API could be constructed -- tried: "
                     + ", ".join(api for api, _ in failures), extra=FILE_ONLY)
        try:
            lines = console_ui.render_noapi_panel(
                list(missing.items()), other, str(SCRIPT_DIR),
                ansi=_ANSI_ENABLED)
            print("\n" + "\n".join(lines))
        except Exception as e:
            logger.debug(f"No-API panel render failed: {e}")
            print("\nERROR: No transcription service could be started -- details in "
                  f"{LOG_FILE.name}. Another key may help: paste it into .env "
                  "(see the README).")

    def switch_api(self):
        """Switch to the next constructible transcription API (#40).

        Skips entries whose transcriber construction fails (typically a
        missing API key) with a file-only log line per skip. If the loop comes
        full circle, stays on the current transcriber and names the missing
        keys. Runs on the hotkey-listener thread: console output must go
        through logger.* (#11), never print().
        """
        if self._keyless:
            # #200 shop-window: current_api is None (no engine constructed), so
            # there is nothing to switch from and AVAILABLE_APIS.index(None) would
            # raise. Answer with the calm keyless panel.
            self._notify_keyless()
            return
        try:
            current_index = AVAILABLE_APIS.index(self.current_api)
            skipped = []  # (api_name, exception) in attempt order

            for step in range(1, len(AVAILABLE_APIS)):
                next_api = AVAILABLE_APIS[(current_index + step) % len(AVAILABLE_APIS)]
                try:
                    new_transcriber = create_transcriber(next_api)
                except Exception as e:
                    skipped.append((next_api, e))
                    # Slot-IDs stay file-only (#44/#109): a successful switch shows
                    # the display label via the SWITCHED panel, a full-circle failure
                    # names the missing env vars in the FAILED panel below.
                    logger.warning(f"Skipped {next_api} ({_describe_construction_failure(e)})",
                                   extra=FILE_ONLY)
                    logger.debug(f"Construction failed for {next_api}: {e}", exc_info=True)
                    continue

                self._adopt_engine(next_api, new_transcriber)
                return

            # Full circle: no other entry is constructible -- stay put.
            missing = sorted({e.env_var for _, e in skipped
                              if isinstance(e, MissingAPIKeyError)})
            current_label = self.transcriber.get_name()
            logger.error(f"No other API available -- staying on {current_label}", extra=FILE_ONLY)
            if missing:
                logger.error(f"Missing API key(s): {', '.join(missing)}", extra=FILE_ONLY)
            switch_key = self._show('switch_api')
            settings_key = self._show('open_settings')
            self._emit_block(
                'switch-failed',
                lambda ansi: console_ui.render_switch_failed(
                    current_label, self._lineup_data(), switch_key, settings_key,
                    missing, ansi=ansi))

        except Exception as e:
            logger.error(f"Error in API switch: {e}", exc_info=True)

    def select_engine(self, api):
        """Select one engine by its own hotkey (#355, D-038), whichever is active now. Runs
        on the hotkey-listener thread, like switch_api. Whoever presses it need not look at
        the console, so a selection that fails is also heard; the engine then stays."""
        if self._keyless:
            play_engine_not_selected()
            self._notify_keyless()
            return
        if api == self.current_api:
            self._adopt_engine(api, self.transcriber)
            return
        try:
            transcriber = create_transcriber(api)
        except Exception as e:
            play_engine_not_selected()
            current_label = self.transcriber.get_name()
            logger.error(f"{api} not selected ({_describe_construction_failure(e)}) "
                         f"-- staying on {current_label}", extra=FILE_ONLY)
            logger.debug(f"Construction failed for {api}: {e}", exc_info=True)
            missing = [e.env_var] if isinstance(e, MissingAPIKeyError) else []
            switch_key = self._show('switch_api')
            settings_key = self._show('open_settings')
            self._emit_block(
                'switch-failed',
                lambda ansi: console_ui.render_switch_failed(
                    current_label, self._lineup_data(), switch_key, settings_key,
                    missing, wanted=API_DISPLAY[api]["label"], ansi=ansi))
            return
        self._adopt_engine(api, transcriber)

    def _adopt_engine(self, api, transcriber):
        """Make this the selected engine, show it and remember it. Selecting the engine that
        is already active replaces nothing, but it is remembered as well: after a start that
        fell through to it, the key press makes it the user's choice (D-008)."""
        already = api == self.current_api
        new_label = transcriber.get_name()
        if not already:
            old_label = self.transcriber.get_name()
            # Slot-IDs stay file-only; the console dim ticker speaks display
            # labels, the panel is the surface (#44/#109).
            logger.info(f"Switching API from {self.current_api} to {api}", extra=FILE_ONLY)
            self.transcriber = transcriber
            self.current_api = api
            logger.info(f"Successfully switched to {new_label}", extra=FILE_ONLY)
            self._ticker(f"switch: {old_label} -> {new_label}")
        switch_key = self._show('switch_api')
        self._emit_block(
            'switched',
            lambda ansi: console_ui.render_switched_panel(
                new_label, self._lineup_data(), switch_key,
                already=already, ansi=ansi))
        # Remember the pick for the next start (#193, D-008). After the
        # panel, so nothing user-visible waits on the disk, and never
        # raising (engine_memory's contract) so it cannot disturb the
        # listener thread. Recorded even while a defaults.api pin outranks
        # it: the file stays truthful, and warm if the pin is ever removed.
        if not engine_memory.write_last_engine(self._state_path, api, AVAILABLE_APIS):
            logger.warning(f"Could not record '{api}' in "
                           f"{engine_memory.STATE_FILENAME} -- the next start "
                           f"will not open on it", extra=FILE_ONLY)

    # ===== HOTKEY CALLBACKS =====

    def _stop_handlers(self):
        """name -> bound handler for the five actions that end a recording. Two
        consumers share it -- the mis-trigger net (#152) and the D-029 toggle
        dispatch in on_start_recording -- so the action->handler coupling exists
        once rather than twice. Built per call, like every other
        HOTKEYS-adjacent derivation."""
        return {
            'stop_recording_clipboard': self.on_stop_recording_clipboard,
            'stop_recording_send': self.on_stop_recording_send,
            'stop_recording_no_insert': self.on_stop_recording_no_insert,
            'stop_recording_keyboard': self.on_stop_recording_keyboard,
            'cancel_recording': self.on_cancel_recording,
        }

    def _handle_mistrigger_during_recording(self) -> bool:
        """
        Detect and handle mis-triggers of start_recording while already recording.

        With RegisterHotKey this should be less likely than with the keyboard
        library's WH_KEYBOARD_LL hook, but kept as a safety net. Uses
        GetAsyncKeyState via is_key_pressed() to check physical key state.

        Which keys get polled derives from the effective HOTKEYS at call time,
        so a rebind reaches the net (#152) -- config.mistrigger_key_map holds the
        derivation and its two skip rules (an ambiguous token shared by two
        candidates, the start action's own key).

        With a D-029 toggle pair configured, this net runs BEFORE the toggle
        dispatch in on_start_recording: a physically held stop key names the
        intended action better than the toggle rule ever could.

        Returns:
            True if a mis-trigger was detected and handled, False otherwise.
        """
        handlers = self._stop_handlers()

        for key_token, action in mistrigger_key_map(HOTKEYS, handlers):
            if is_key_pressed(key_token):
                logger.warning(f"Mis-trigger detected: start_recording triggered but "
                               f"'{key_token}' of {self._show(action)} is pressed")
                logger.info(f"Correcting to {action}")
                handlers[action]()
                return True

        return False

    def on_start_recording(self):
        """Callback for start recording hotkey"""
        if self._keyless:
            # #200 shop-window: no transcriber to record into -- answer with the
            # calm keyless panel instead of opening the mic and crashing on None.
            self._notify_keyless()
            return
        if not self.audio_recorder.is_recording:
            hotkey_display = self._show('start_recording')
            logger.info(f"Recording started ({hotkey_display})", extra=FILE_ONLY)

            # Refuse to start when the recording loop is gone: nothing would consume the frames.
            if self.recording_thread and self.recording_thread.is_alive():
                # Alive is not enough: a native audio call (e.g. get_read_available)
                # can wedge inside record_chunk() and pin the recording loop there
                # forever, holding _stream_lock, while Layer 2 keeps the hotkeys
                # alive (#128). Such a thread is is_alive() yet never captures
                # another chunk, so starting here would produce a silent
                # "recording". A frozen liveness tick is the tell -- refuse to
                # start and point the user at a restart. (Only the W-flow needs
                # this: push-to-talk runs on the recording loop itself, so a
                # wedged loop never fires PTT in the first place.)
                tick_age = time.monotonic() - self._recording_loop_last_tick
                if tick_age > RECORDING_LOOP_STALE_SECONDS:
                    logger.error(f"Recording loop unresponsive: last tick {tick_age:.0f}s ago "
                                 f"(threshold {RECORDING_LOOP_STALE_SECONDS:.0f}s)", extra=FILE_ONLY)
                    logger.error("The recording loop is not responding (wedged audio driver) -- please restart Thoughtborne.")
                    return
            else:
                logger.error("Recording loop thread is not running -- cannot start a recording")
                logger.error("Recording loop thread has died. Please restart the application.")
                return

            # Start recording (this also opens the audio stream)
            if not self.audio_recorder.start_recording():
                # The audio stream could not be opened (no device, or Windows denied
                # mic access). The two detail lines stay file-only; the user gets the
                # panel instead of a red wall (#179). _emit_block only enqueues, so it
                # is safe on this listener thread, like the REC strip below (#11).
                logger.error("Failed to start recording - audio stream could not be opened",
                             extra=FILE_ONLY)
                logger.error("Could not open audio stream. Check audio device connection.",
                             extra=FILE_ONLY)
                self.output_manager.update_last_transcript("")  # this was the last recording (#353)
                self._emit_block(
                    'mic-failed',
                    lambda ansi: console_ui.render_mic_failed(
                        self.transcriber.get_name(), self._footer_keys(), ansi=ansi))
                return

            # REC strip once the mic is actually open (#109): shows the stop
            # options the user needs right now. Only the W-flow gets it at the
            # start -- PTT stops on the trigger release and needs no stop hints.
            self._emit_rec_strip()

            self._start_live_session()
        else:
            # Already recording. The mis-trigger net first (#152): a physically
            # held stop key names the intended action better than the toggle
            # rule below ever could.
            if self._handle_mistrigger_during_recording():
                return  # Mis-trigger was handled, correct action executed

            # D-029 toggle: with a stop action sharing the start combo, the
            # second press of that combo IS the partner's stop press -- same
            # handler, same delivery, as if its own key had been hit.
            partner = toggle_stop_action(HOTKEYS)
            if partner is not None:
                self._stop_handlers()[partner]()
                return

            # No toggle configured: the start combo resumes a paused recording
            # (D-034) and means nothing while one runs.
            if self.audio_recorder.paused:
                self._resume_recording(self._show('start_recording'))
                return
            logger.debug("start_recording ignored - already recording (no mis-trigger detected)")

    def _start_live_session(self):
        """Give the recording that just began a live session, if the engine is a live
        one. Both start paths come through here (#251).

        The field is set in any case: an older session still in it would put its text
        into this dictation. And a session that cannot start costs neither the
        recording nor push-to-talk: the text then comes from the saved file."""
        live = None
        selected = self.transcriber     # read once: push-to-talk is not on the hotkey thread
        if selected.is_live:
            try:
                live = selected.start_session(self.audio_recorder.frames)
            except Exception as e:
                logger.error(f"Live session could not start, the text will come from the "
                             f"saved recording: {e}", exc_info=True)
        self._active_live_transcriber = live

    def _emit_rec_strip(self, paused=False):
        """The recording strip in its running or its paused form (#350). Both
        forms list the same keys, so the actions stand here once. A push-to-talk
        recording gets no strip at its start, but it gets one when it is paused
        or resumed: the state has to show, and the keys listed do work there."""
        self._emit_block(
            'paused' if paused else 'recording',
            lambda ansi: console_ui.render_rec_strip(
                # a set of names, not an order -- _pairs supplies the order
                self._pairs(['stop_recording_clipboard', 'stop_recording_send',
                             'stop_recording_no_insert', 'stop_recording_keyboard',
                             'cancel_recording', 'pause_recording']),
                paused=paused, ansi=ansi))

    def on_pause_recording(self):
        """Callback for the pause hotkey (#350, D-034): pauses the running
        recording, or resumes the paused one. Outside a recording it does
        nothing."""
        if not self.audio_recorder.is_recording:
            logger.debug("pause_recording ignored - no recording running")
            return
        if self.audio_recorder.paused:
            self._resume_recording(self._show('pause_recording'))
            return

        # The switch first, so capture stops at once.
        self.audio_recorder.set_paused(True)
        live = self._active_live_transcriber
        self._active_live_transcriber = None
        logger.info(f"Recording paused ({self._show('pause_recording')})", extra=FILE_ONLY)
        self._emit_rec_strip(paused=True)
        if live is not None:
            # D-034: the first pause ends the live session -- a recording that
            # had a pause takes its text from the saved file (_stop_prologue).
            live.cancel_session()

    def _resume_recording(self, hotkey_display):
        """Resume the paused recording -- from the pause key or the start key."""
        self.audio_recorder.set_paused(False)
        logger.info(f"Recording resumed ({hotkey_display})", extra=FILE_ONLY)
        self._emit_rec_strip()

    def _stop_prologue(self, debounce_action=None):
        """The shared prologue of the five stop paths (#330): take the live session
        out of its field, stop the recorder, take the crash-safety sidecar, stamp
        `debounce_action`'s stop-debounce slot -- None for the paths that have no
        insert-last-text branch to guard (the no-insert action, and the PTT stop
        for its own documented reason) -- and log the duration. The session comes
        before the stop because a recording started while the microphone still
        closes puts its own into the field (#251). The engine selected now
        transcribes the whole recording, whichever was selected while it ran (D-038).
        If that is a file engine, a session still running is ended without a text. If
        it is the live one and there is no session -- a pause ended it (D-034), it could
        not start, or a file engine was selected at the start -- the Soniox file engine
        takes the saved file instead, as an ordinary file run.

        Returns (frames, duration, sidecar, recording_transcriber)."""
        selected = self.transcriber
        live = self._active_live_transcriber
        self._active_live_transcriber = None
        if live is not None and not selected.is_live:
            live.cancel_session()
            live = None
        frames, duration = self.audio_recorder.stop_recording()
        sidecar = self.audio_recorder.take_finished_sidecar()
        if debounce_action is not None:
            self._stop_insert_debounce[debounce_action] = time.time()
        recording_transcriber = live or selected
        if live is None and selected.is_live:
            try:
                recording_transcriber = self._soniox_file_transcriber()
            except Exception as e:
                # Nothing may raise here: the frames are already taken and the
                # worker not yet started. The live transcriber then finds no
                # session and takes its existing empty-live fallback.
                logger.debug(f"Soniox file transcriber unavailable: {e}")
        logger.info(f"Recording duration: {duration:.1f} seconds")
        return frames, duration, sidecar, recording_transcriber

    def _stop_action(self, action):
        """The one body behind the four stop hotkeys (#330): while recording,
        stop and process; outside one, insert the last transcript again or say
        why there is none (#353) -- inserting actions only, and debounced per
        action (#152). The deliver kwargs and the log notes come from
        _STOP_DELIVER[action]; the on_stop_recording_* methods stay the named
        entry points that the registration map, the mis-trigger net and the
        wiring driver bind."""
        row = _STOP_DELIVER[action]
        hotkey_display = self._show(action)

        if self.audio_recorder.is_recording:
            stop_note = f" - {row['stop_note']}" if row['stop_note'] else ""
            logger.info(f"Recording stopped ({hotkey_display}){stop_note}")

            frames, duration, sidecar, recording_transcriber = self._stop_prologue(
                action if row['inserts_later'] else None)

            kwargs = dict(row['kwargs'])
            if row['inserts_later']:
                kwargs['wait_for_keys'] = self._wait_keys(action)
            if self.start_processing_thread(frames, duration,
                                            transcriber_override=recording_transcriber,
                                            sidecar=sidecar, **kwargs):
                note = f" ({row['processing_note']})" if row['processing_note'] else ""
                logger.info(f"Processing in background{note}...", extra=FILE_ONLY)
                if row['inserts_later']:
                    logger.info(f"You can start a new recording with "
                                f"{self._show('start_recording')}!", extra=FILE_ONLY)
                else:
                    # This line belongs to inserts_later=False rather than to the
                    # Y key: nothing was inserted, so the two insert-last-text
                    # hotkeys are how the transcript reaches the cursor at all.
                    logger.info(f"Press {self._show('stop_recording_clipboard')} or "
                                f"{self._show('stop_recording_keyboard')} to insert later, or "
                                f"{self._show('start_recording')} for new recording",
                                extra=FILE_ONLY)

        elif row['inserts_later'] and self._stop_debounce_elapsed(action):
            # Insert last text, the same way this action's stop would have
            logger.debug(f"{hotkey_display} pressed - inserting last text{row['insert_note']}")
            if not self.output_manager.insert_last_transcript(
                    wait_for_keys=self._wait_keys(action), **row['kwargs']):
                if any(t.is_alive() for t in self.active_threads):
                    logger.info("Nothing inserted -- last recording is still being transcribed")
                else:
                    # Also what a press right after the start gets.
                    logger.info(f"Nothing inserted -- no text from last recording "
                                f"(history: {self._show('open_history')})")

    def on_stop_recording_keyboard(self):
        """Callback for stop recording / insert last text (keyboard mode)"""
        self._stop_action('stop_recording_keyboard')

    def on_stop_recording_clipboard(self):
        """Callback for stop recording / insert last text (clipboard mode)"""
        self._stop_action('stop_recording_clipboard')

    def on_stop_recording_send(self):
        """
        Callback for stop recording and send (insert + press Enter)

        Uses Ctrl+Alt+D by default. Perfect for sending messages to chatbots/Claude Code.
        """
        self._stop_action('stop_recording_send')

    def on_stop_recording_no_insert(self):
        """
        Callback for stop recording without automatic insertion (process only)

        Note: Uses Y key on German QWERTZ keyboards.
        """
        self._stop_action('stop_recording_no_insert')

    def on_cancel_recording(self):
        """Callback for cancel recording"""
        if self.audio_recorder.is_recording:
            hotkey_display = self._show('cancel_recording')
            logger.info(f"Recording cancelled ({hotkey_display})", extra=FILE_ONLY)
            self._emit_block(
                'cancelled',
                lambda ansi: console_ui.render_cancelled_strip(
                    ansi=ansi))

            # Cancel live session if active
            if self._active_live_transcriber is not None:
                self._active_live_transcriber.cancel_session()
                self._active_live_transcriber = None

            self.audio_recorder.cancel_recording()

    # ===== Push-to-talk (#66) =====
    # Opt-in double-tap-and-hold gesture, driven from the recording loop thread.
    # These methods only ever CALL the same public audio_recorder /
    # start_processing_thread entry points the W-flow callbacks use; they do not
    # touch any existing callback. All of this is dead code unless PTT is enabled
    # (self._ptt is None otherwise), so the default-off feature cannot affect the
    # existing flow. The polling design is also structurally immune to the
    # self-injection recursion that plagues low-level keyboard hooks: there are no
    # key events to recurse, only physical-state reads.

    def _ptt_tick(self):
        """One push-to-talk detector step, run on the recording loop thread.

        PTT stays inert while a recording is active that it does NOT own (a
        Ctrl+Alt+W session): the detector is reset and we bail, so PTT can never
        start a second session or steal an in-flight W recording. When PTT owns
        the recording, the detector drives the stop on trigger release. If that
        recording ends through another door first (a stop hotkey, cancel, device
        loss), the next tick lets go: ownership cleared, detector reset (#250).
        """
        if self._ptt is None:
            return

        if self.audio_recorder.is_recording and not self._ptt_owns_recording:
            # A foreign (W-owned) recording is in progress -> stay inert.
            self._ptt.reset()
            return

        if self._ptt_owns_recording and not self.audio_recorder.is_recording:
            # The recording PTT owns ended through another door (a stop hotkey,
            # cancel, device loss -- #250): let go. Clearing the flag alone would
            # stop the next recording being hijacked but leave the detector in
            # RECORDING, swallowing an immediate re-gesture; resetting alone
            # would leave the flag to hijack. Both, then bail like the guard above.
            logger.debug("PTT ownership released: the recording it owned ended "
                         "through another door")
            self._ptt_owns_recording = False
            self._ptt.reset()
            return

        trig = is_vk_pressed(self._ptt_trigger_vk)
        blocker = is_vk_pressed(VK_RMENU)
        # The foreign-key scan only matters while arming; skip it in the steady
        # states (IDLE / RECORDING) to keep the per-tick cost negligible.
        foreign = self._ptt_foreign_key_down() if self._ptt.needs_foreign_scan() else False

        action = self._ptt.update(
            KeyboardSnapshot(trig, blocker, foreign), time.monotonic())

        if action is PttAction.START:
            if self._keyless:
                # #200 shop-window: PTT has no transcriber to record into. Refuse
                # the gesture with the same calm notice as the W-flow -- once per
                # gesture (this branch fires on the START transition, not every
                # tick) -- and reset the detector to inert, mirroring the
                # start-failed path in _ptt_start_recording.
                self._notify_keyless()
                self._ptt.reset()
                return
            self._ptt_start_recording()
        elif action is PttAction.STOP:
            self._ptt_stop_and_insert()

    def _ptt_foreign_key_down(self) -> bool:
        """True if any curated key other than the trigger / Ctrl pair / Right-Alt
        is physically down (#66). Bounded poll via GetAsyncKeyState, called only
        during the arming window. This is what keeps Ctrl+C -> Ctrl+V and other
        chords from ever firing PTT: the content key disarms the gesture."""
        for vk in self._ptt_foreign_vks:
            if is_vk_pressed(vk):
                return True
        return False

    def _ptt_start_recording(self):
        """Start a recording owned by push-to-talk. Mirrors on_start_recording's
        sequence minus the loop-thread liveness check (we ARE on that thread, so
        it is alive by definition)."""
        if self.audio_recorder.is_recording:
            return  # belt-and-suspenders: never start a second session
        logger.info("Recording started (push-to-talk)")
        if not self.audio_recorder.start_recording():
            logger.error("Failed to start recording (push-to-talk) - audio stream could not be opened")
            self.output_manager.update_last_transcript("")  # this was the last recording (#353)
            self._ptt.reset()
            return
        self._ptt_owns_recording = True

        self._start_live_session()

    def _ptt_stop_and_insert(self):
        """Stop a PTT-owned recording and start processing, using the configured
        insert path -- through the shared stop prologue and deliver table of the
        stop hotkeys (#330). Does NOT touch the per-action stop debounce slots
        (#152): those guard the stop-and-insert hotkeys from double-firing a
        stop-then-insert on the same chord; PTT's stop is a key RELEASE that
        cannot double-fire a stop hotkey, so the slots are irrelevant and left
        untouched to avoid perturbing the W-flow's state."""
        if not self.audio_recorder.is_recording:
            # A stop hotkey (or cancel) already ended this recording through its
            # own door -- just clear ownership and no-op. Still needed despite
            # the tick-head guard (#250): a door can close between that check and
            # this STOP landing in the same tick. No detector reset needed --
            # emitting STOP already put the machine back to IDLE.
            self._ptt_owns_recording = False
            return
        logger.info("Recording stopped (push-to-talk)")

        frames, duration, sidecar, recording_transcriber = self._stop_prologue()
        self._ptt_owns_recording = False

        if self.start_processing_thread(frames, duration,
                                        transcriber_override=recording_transcriber,
                                        sidecar=sidecar, **self._ptt_insert_kwargs()):
            logger.info("Processing in background (push-to-talk)...")

    def _ptt_insert_kwargs(self) -> dict:
        """The deliver kwargs of the configured PTT insert path: the very
        _STOP_DELIVER row its hotkey twin reads (#330). Only the wait key is
        PTT's own -- its source is push_to_talk.trigger, not a hotkey combo --
        and a non-inserting mode gets none, like its twin. The wait key only
        guards against a too-fast trigger re-press -- at PTT stop the trigger is
        already released, so the wait loop clears within a tick (no added
        latency)."""
        row = _STOP_DELIVER[_PTT_MODE_ACTION.get(self._ptt_insert,
                                                 'stop_recording_keyboard')]
        kwargs = dict(row['kwargs'])
        if row['inserts_later']:
            # The trigger's COMBINED modifier name (#152): is_key_pressed knows no
            # side-specific names, so 'lctrl'/'rctrl' both have to read through
            # 'ctrl' (VK_CONTROL) and 'lalt' through 'alt' (VK_MENU) -- a name it
            # does not know would poll as never-pressed, leaving the wait inert.
            # Combined is also what the guard means: no Alt still down, either side.
            kwargs['wait_for_keys'] = ['alt'] if PTT_TRIGGER == 'lalt' else ['ctrl']
        return kwargs

    def on_retry_last_failed(self):
        """Callback for retry last transcription (Ctrl+Alt+R, Issue #24).

        A failed recording comes first. With none waiting, the last recording is
        transcribed again on the selected engine, whatever its first run returned
        (D-001, 2026-12-26 addendum).

        Runs on the listener thread, so it must only read the slot and spawn a
        worker -- never transcribe inline (that would freeze Stop/Cancel/Exit).
        A user cancel never reaches a worker, so it can never become the retry
        target; no cancel-guard needed here."""
        if self._keyless:
            # #200 shop-window: no engine to transcribe with. Any recovered /
            # salvaged audio is untouched and stays retryable once a key is added
            # and the tool restarts (D-001); refuse calmly, never hand None to a
            # worker.
            self._notify_keyless()
            return
        hotkey_display = self._show('retry_last_failed')

        # Before the slot: a worker failing in between has then filled it.
        transcribing = any(t.is_alive() for t in self.active_threads)
        with self._last_failed_lock:
            rec = self._last_failed  # atomic local copy of the reference
        if rec is None:
            if self._last_recording is None:
                logger.info(f"{hotkey_display} pressed but nothing to retry yet")
                return
            if transcribing:
                # The last recording may be the one in flight, which is never
                # retried on top of itself (#259) -- and falling back to the one
                # before it would insert a text nobody asked for.
                logger.info(f"{hotkey_display} pressed while a transcription is still running "
                            f"-- press it again afterwards")
                return
            timestamp, duration = self._last_recording
            # Looked up by timestamp: a transcribed archive has been renamed to
            # carry its engine (#62), a rescued one carries _recovered (#98).
            archived_mp3 = next(ARCHIVE_FOLDER.glob(f"voice_{timestamp}*.mp3"),
                                ARCHIVE_FOLDER / f"voice_{timestamp}.mp3")
            rec = _FailedRecording(str(archived_mp3), duration, timestamp, untranscribed=False)
        if not Path(rec.archived_mp3_path).exists():
            # Archive gone (manually cleared, never written). Leave the slot
            # as-is so a repeated R just no-ops rather than silently forgetting.
            logger.warning(f"Retry target missing on disk: {rec.archived_mp3_path}")
            return

        # Mirror start_processing_thread's bookkeeping on the same thread.
        self.active_threads = [t for t in self.active_threads if t.is_alive()]
        if len(self.active_threads) >= MAX_PARALLEL_TRANSCRIPTIONS:
            logger.warning(f"Maximum parallel transcriptions reached ({MAX_PARALLEL_TRANSCRIPTIONS}) "
                           f"-- retry deferred, press {hotkey_display} again")
            return

        sequence_number = self.output_manager.get_next_sequence_number()
        # Snapshot the selected engine here on the listener thread -- where
        # switch_api also runs -- so the retry runs on one stable engine
        # reference and can't race a mid-flight Ctrl+Alt+L. Mirrors how
        # start_processing_thread snapshots self.transcriber at its call site (#107).
        transcriber = self.transcriber
        thread = threading.Thread(
            target=self.retry_recording_thread,
            args=(rec, sequence_number, transcriber),
            name=f"Retry-{sequence_number}-{datetime.datetime.now().strftime('%H%M%S%f')}"
        )
        thread.daemon = True
        thread.start()
        self.active_threads.append(thread)
        self._last_recording = (rec.origin_timestamp, rec.duration)

        logger.info(f"Retry started ({hotkey_display}) for recording from "
                    f"{rec.origin_timestamp} (Seq: {sequence_number})", extra=FILE_ONLY)

    def retry_recording_thread(self, rec: '_FailedRecording', sequence_number: int, transcriber):
        """Worker: re-transcribe an archived MP3 and insert at the cursor like a
        fresh dictation (Issue #24).

        Honors the currently selected engine when it is file-capable -- every
        slot but Soniox Live (#107): switching engine with
        Ctrl+Alt+L and retrying is the escape hatch when one API is broken. Only
        when the selection is Soniox Live does it fall back to the fixed Soniox
        async file lane (_run_empty_transcript_fallback), since a live session
        can't re-stream an archived file. A successful retry resolves the slot;
        a failed retry keeps it retryable, so a switch-and-retry routes around an
        outage."""
        thread_name = threading.current_thread().name
        timestamp = self.get_unique_timestamp()

        with self.processing_lock:
            self.processing_counter += 1
            current_count = self.processing_counter
        logger.info(f"[{thread_name}] Retrying recording from {rec.origin_timestamp} "
                    f"as sequence {sequence_number} (active: {current_count})", extra=FILE_ONLY)

        # Insert via clipboard, the project default insert path, with typing the
        # fallback for apps that block paste. The user is still holding the retry
        # combo when this fires, so wait_for_key_release below defers the paste
        # until those keys clear -- otherwise the Ctrl+V collides with the
        # still-held modifiers, the same guard the clipboard stop path relies on.
        task = TranscriptionTask(
            sequence_number=sequence_number,
            timestamp=timestamp,
            use_clipboard=True,
            auto_insert=True,
            wait_for_key_release=True,
            trigger_keys=self._wait_keys('retry_last_failed'),
        )

        try:
            self._ticker(f"[Seq: {sequence_number}] Retrying archived recording from {rec.origin_timestamp}...")
            retry_any_error = False
            retry_reason = None
            if transcriber.is_live:
                # A live session can't re-stream a file, so re-transcribe through
                # the fixed Soniox async file lane, exactly as before; its
                # FALLBACK ACTIVE block names the engine.
                transcript, engine, retry_any_error, retry_reason = self._run_empty_transcript_fallback(
                    mp3_path=rec.archived_mp3_path,
                    duration=rec.duration,
                    sequence_number=sequence_number,
                    thread_name=thread_name,
                )
            else:
                # Honor the selected file-capable engine (#107). Every slot's
                # engine is statically known from its type, and every engine
                # reports errored + reason through the error sink (#138).
                self._ticker(f"[Seq: {sequence_number}] Retrying via {transcriber.get_name()}...")
                error_tag = _ErrorTag()
                transcript = transcriber.transcribe(rec.archived_mp3_path, rec.duration, error_sink=error_tag)
                engine = engine_code(transcriber)
                retry_any_error = error_tag.errored
                retry_reason = error_tag.reason
            transcript = transcript.rstrip('\n')

            # #138 (generalizing #133): a clean-but-empty retry on ANY engine is
            # the honest "no speech" verdict; an errored retry stays conservative
            # and retryable, so switch-and-retry (Ctrl+Alt+L, then R) remains the
            # escape hatch out of an outage, now naming the reason (#159). For
            # Soniox Live this is bit-identical to before (is_live was always True
            # on that path, and its file chain still supplies retry_any_error).
            no_speech_verdict = not retry_any_error

            if transcript:
                # Mirror a normal successful transcription (#91): save under the
                # recording's ORIGIN timestamp so the audio<->transcript pair
                # re-forms by timestamp -- restoring the #62 invariant the #24
                # retry path used to break. save_transcript is base-class file
                # I/O, so self.transcriber (whatever instance is current) is
                # fine -- it's not API-specific.
                self.transcriber.save_transcript(transcript, rec.origin_timestamp, engine=engine)
                # Tag the archived audio with the producing engine. Two shapes
                # reach here: the bare voice_<ts>.mp3 (a normal failed slot, or a
                # #106 clean-exit salvage) is tagged by the timestamp-based
                # rename; a kill-recovered voice_<ts>_recovered.mp3
                # (audio_handler.recover_partial_files) is tagged path-based,
                # inserting the token before the _recovered marker (#98). Any
                # other shape is left untouched, as before. Both taggers are
                # best-effort/never-raise: a failed rename degrades only the
                # audio name, the pair still re-forms by the shared <ts> via the
                # transcript saved above.
                archived_name = Path(rec.archived_mp3_path).name
                if archived_name == f"voice_{rec.origin_timestamp}.mp3":
                    self.audio_recorder.tag_archive_with_engine(rec.origin_timestamp, engine)
                elif _RECOVERED_ARCHIVE_RE.match(archived_name):
                    self.audio_recorder.tag_recovered_archive_with_engine(rec.archived_mp3_path, engine)
                # else: an unrecognized archive name -- skip tagging, as before.
                self.output_manager.update_last_transcript(transcript, sequence_number)
                task.transcript = transcript
                task.is_complete = True
                self._resolve_failed_slot(rec)
                # Retire the persistent marker(s) (#114). Keys on the PRE-tag stem
                # (rec.archived_mp3_path) -- the marker was written under that name,
                # even though the engine tagging just above may have renamed the mp3.
                # delete_superseded_retry_markers additionally drops every marker
                # older than rec, so an already-superseded recording cannot resurrect
                # on a later start ("newest wins", #24). Both best-effort, run on the
                # worker thread and outside _last_failed_lock -- rec was transcribed,
                # so its marker must go regardless of the in-memory slot's identity.
                # Known narrow edge, accepted (#259): since a dictation carries its
                # marker while it is being transcribed, this prune also drops the
                # marker of an OLDER dictation still in flight. Should the process
                # then end before that one returns, the next start does not offer it
                # (its audio stays in history/audio/). Guarding it would need
                # bookkeeping of in-flight dictations, which D-001 rules out.
                delete_retry_marker(rec.archived_mp3_path)
                delete_superseded_retry_markers(rec.origin_timestamp)
                logger.info(f"[{thread_name}] Retry for sequence {sequence_number} ready", extra=FILE_ONLY)
                self._ticker(f"[Seq: {sequence_number}] Retry completed, waiting for output...")
            elif no_speech_verdict:
                # A clean-but-empty retry on the selected engine (#138, generalizing
                # #133): no transport/API error -- no speech, a final verdict a retry
                # cannot change. Drop the marker and clear the in-memory slot (no
                # start offers it again, and the slot is free), keep the audio in
                # history, and say so honestly (the calm 'no speech' panel) instead of
                # a misleading FAILED + retry hint.
                logger.info(f"[{thread_name}] Retry empty (no speech) for sequence {sequence_number} "
                            f"-- marker cleared, audio kept", extra=FILE_ONLY)
                delete_retry_marker(rec.archived_mp3_path)
                self._resolve_failed_slot(rec)
                task.no_speech = True
                task.is_complete = True
            else:
                # Empty AND the retry flagged a transport/API error (#138: every slot
                # reports through the error sink now, so this is the errored path on
                # any engine -- a clean-but-empty retry took the no-speech branch
                # above). Keep it retryable so switch-and-retry stays the escape hatch
                # (#133 acceptance / the engine-switch rescue path), AND
                # reset the announcement to one more panel (#134 F-1): delete + fresh
                # write leaves a single, un-announced marker -- the delete also clears
                # any prior _seen flavor, which would otherwise keep the panel
                # suppressed. Net marker persistence is unchanged; only the _seen bit
                # is reset. The FAILED panel drives via the OutputManager (#109).
                # A redo of an already transcribed recording has no marker to renew.
                logger.warning(f"[{thread_name}] Retry failed for sequence {sequence_number} "
                               f"-- recording from {rec.origin_timestamp} stays retryable",
                               extra=FILE_ONLY)
                if rec.untranscribed:
                    delete_retry_marker(rec.archived_mp3_path)
                    write_retry_marker(rec.archived_mp3_path, rec.duration)
                task.is_error = True
                task.error_reason = retry_reason  # #159 renders it on the FAILED panel
                task.error_provider = _error_provider(transcriber)
                # #159: a live retry reaches FAILED only through the async file
                # chain -- the empty-lane "came back empty" case (mirror of the
                # in-session branch). is_live is True only for Soniox Live. Auth and
                # no-credit are the exceptions: a rejected key and an empty balance are
                # conclusive, so they keep their own guidance rather than the "came back
                # empty" retry nudge (#179 extends the auth carve-out to no-credit).
                task.error_inconclusive = transcriber.is_live and retry_reason not in ("auth", "no-credit")
                task.is_complete = True
                # Failed retry: the slot (or _last_recording) already points at rec, leave it retryable.

            self.output_manager.add_task(task)

        except Exception as e:
            logger.error(f"[{thread_name}] Error retrying sequence {sequence_number}: {e}", exc_info=True)
            # console shows the dim red ERROR log line; the FAILED panel follows. A
            # raised transport error keeps the recording retryable and resets the
            # announcement to one more panel (#134 F-1), mirroring the empty-with-
            # error branch above -- net marker persistence unchanged, only the _seen
            # bit is reset (delete clears any prior flavor, then a fresh un-announced
            # write). Both best-effort/never-raise; rec.archived_mp3_path existence
            # was checked in on_retry_last_failed.
            if rec.untranscribed:
                delete_retry_marker(rec.archived_mp3_path)
                write_retry_marker(rec.archived_mp3_path, rec.duration)
            task.is_error = True
            task.is_complete = True
            self.output_manager.add_task(task)

        finally:
            with self.processing_lock:
                self.processing_counter -= 1
                current_count = self.processing_counter
            logger.info(f"[{thread_name}] Retry for sequence {sequence_number} finished (active: {current_count})", extra=FILE_ONLY)

    def on_test_transcription(self):
        """Callback for test transcription hotkey"""
        self.handle_test_transcription()

    def on_switch_api(self):
        """Callback for switch API hotkey"""
        self.switch_api()

    def on_open_history(self):
        """Open the unified history folder in Explorer (#50).

        Runs on the listener thread -> logger.* only (#11). os.startfile is
        non-blocking. The folder is (re)created first so the hotkey also works
        if the user deleted it mid-session.
        """
        try:
            HISTORY_FOLDER.mkdir(parents=True, exist_ok=True)
            os.startfile(str(HISTORY_FOLDER))
            logger.info(f"Opened history folder: {HISTORY_FOLDER}")
        except OSError as e:
            logger.error(f"Could not open the history folder {HISTORY_FOLDER}: {e}")

    def _insertion_pending(self) -> bool:
        """True while a transcript is still being produced or waiting to be inserted
        (#196): a processing worker is in flight (processing_counter), or the output
        manager holds a completed-but-not-yet-pasted task. Bridges the gap between
        is_recording -- already False once the stop key lands -- and the actual
        paste. The counter drops the moment a task is handed to the output manager,
        so the output-side query covers the pop->paste tail the counter no longer
        does."""
        with self.processing_lock:
            if self.processing_counter > 0:
                return True
        return self.output_manager.has_pending_output()

    def on_open_settings(self):
        """Open the settings app from the running tool (#164; Ctrl+Alt+G,
        'G as in gear'). Runs on the listener thread -> logger.* only (#11).

        Ignored only while an insertion is still pending (#196; the recording
        half was dropped in #217): opening a window in the seconds between the
        stop key and the paste would steal focus from the insertion target.
        Opening during an active recording is allowed -- the settings app is a
        separate process that leaves the recording loop untouched, and the one
        case that could drop the in-flight recording, a mid-recording Save &
        restart, is salvaged (the audio is saved on the clean shutdown and
        Ctrl+Alt+R re-transcribes it after the relaunch, #202/D-001). An ignored
        press prints a calm console line (INFO) instead of a DEBUG line the
        INFO-pinned console never shows. Spawns the settings app in normal
        (non-wizard) mode, detached/non-blocking; never raises. The app enforces
        a single window itself (D-009), so a repeat press focuses the existing
        one."""
        if self._insertion_pending():
            logger.info("Settings not opened -- finishing the last dictation "
                        f"({self._show('open_settings')})")
            return
        if self._launch_settings_app():
            logger.info(f"Opened the settings app ({self._show('open_settings')})")
        else:
            logger.error("Could not open the settings app "
                         "(thoughtborne_settings.py missing or launch failed)")

    def on_exit_program(self):
        """Exit hotkey (Ctrl+Alt+4): end the whole app, an open settings window
        included (#222, D-014 -- one program, one exit). The settings window is
        closed best-effort and non-blocking BEFORE the tool's own teardown, so both
        disappear together; the tool exits regardless of whether a window was found.
        The #202 restart path shuts down via stop_program directly from the recording
        loop and never reaches here, so the Save-&-Restart-owned window is never
        closed out from under it. Runs on the hotkey-listener thread -> logger.* only
        (#11); the close is wrapped so a settings_instance fault can never hang the
        quit (the function is already fail-open -- this is suspenders)."""
        try:
            closed = settings_instance.close_existing_settings_windows()
            if closed:
                logger.info(f"Closed {closed} settings window(s) on exit",
                            extra=FILE_ONLY)
        except Exception as e:
            logger.debug(f"Close-settings-on-exit failed: {e}")
        self.stop_program()

    def _salvage_active_recording(self, reason: str) -> Optional[str]:
        """Stop an in-flight recording and persist it via the normal archive
        path, WITHOUT transcription (#49 layer 1). Returns the archive path,
        or None when there was nothing to salvage or the save failed.

        Thread-safe and idempotent: callable from the listener thread (exit
        hotkey) and the main thread (cleanup after Ctrl+C / Ctrl+Break); the
        flag keeps a second caller from double-saving. Runs on the listener
        thread in the hotkey case, so console output goes through logger.*
        only (#11). No call in here blocks unbounded: stop_recording() closes
        the stream on a bounded #128 budget (~4 s worst case on a driver-wedged
        device: 2 s lock-acquire + 2 s close-join), cancel_session() returns at
        once, and save_recording() is local file I/O plus MP3 encode.
        """
        with self._salvage_lock:
            if self._salvage_done or not self.audio_recorder.is_recording:
                return None
            self._salvage_done = True

        # Frames first (stop capture, sidecar writer gets its stop signal),
        # then tear down the live session -- minimizes the time the audio
        # lives in RAM only.
        frames, duration = self.audio_recorder.stop_recording()
        sidecar = self.audio_recorder.take_finished_sidecar()
        live = self._active_live_transcriber
        self._active_live_transcriber = None
        if live is not None:
            live.cancel_session()

        if not frames:
            if sidecar is not None:
                sidecar.discard()
            return None

        timestamp = self.get_unique_timestamp()
        try:
            wav_path, mp3_path = self.audio_recorder.save_recording(frames, timestamp)
            self.audio_recorder.cleanup_temp_files(wav_path, mp3_path)
            archive = str(ARCHIVE_FOLDER / f"voice_{timestamp}.mp3")
            # File keeps the full salvage detail (file-only); the console gets the
            # visible SAVED strip below so the user leaving mid-recording learns
            # nothing was lost and how to continue (#106/#109).
            logger.warning(f"Recording was still running ({reason}) -- audio saved "
                           f"({duration:.1f}s, not transcribed): {archive}", extra=FILE_ONLY)
            retry_key = self._show('retry_last_failed')
            self._emit_block(
                'exit-saved',
                lambda ansi: console_ui.render_saved_strip(
                    duration, retry_key, ansi=ansi))
            # Arm the next start's retry offer (#106). A clean exit leaves no
            # .partial (unlike a hard kill), so without this marker startup
            # recovery finds nothing and Ctrl+Alt+R reports "nothing to retry".
            # Written AFTER save_recording (the archive exists) but BEFORE the
            # sidecar is discarded: if the marker cannot be written, keep the
            # sidecar so recover_partial_files() still rescues the audio next
            # start -- the audio is never left un-recoverable.
            marker_ok = write_retry_marker(archive, duration)
            if sidecar is not None:
                if marker_ok:
                    sidecar.discard()  # only after the archive write AND marker
                else:
                    logger.warning(f"Retry marker not written -- keeping crash-safety "
                                   f"sidecar for next-start recovery: {sidecar.path}",
                                   extra=FILE_ONLY)
            return archive
        except Exception as e:
            kept = (f" Partial audio kept for next-start recovery: {sidecar.path}"
                    if sidecar is not None else "")
            logger.error(f"Could not save the running recording ({reason}): {e}.{kept}")
            return None

    def stop_program(self, salvage_reason="exit hotkey"):
        """Stop the program. `salvage_reason` labels the salvage log line so a
        restart-driven shutdown (#202) reads truthfully, defaulting to the exit
        hotkey for every existing caller."""
        logger.info("Program exit requested", extra=FILE_ONLY)

        # Salvage an in-flight recording before any teardown (#49): exiting
        # mid-recording used to discard the audio -- the original incident.
        self._salvage_active_recording(salvage_reason)

        # Set running flag to false
        self.running = False

        # Stop hotkey manager first (unregisters all hotkeys)
        if self.hotkey_manager:
            self.hotkey_manager.stop()

        # Stop output manager
        self.output_manager.stop()

        # Wait for active threads
        if self.active_threads:
            logger.info(f"Waiting for {len(self.active_threads)} active processing...", extra=FILE_ONLY)
            for thread in self.active_threads:
                if thread.is_alive():
                    thread.join(timeout=5)

    def status_display_thread(self):
        """Display status updates periodically"""
        while self.running:
            time.sleep(STATUS_UPDATE_INTERVAL)
            with self.processing_lock:
                if self.processing_counter > 0:
                    self._ticker(f"[STATUS] Active processing: {self.processing_counter}")

    def _hotkey_suspend_tick(self):
        """One poll of the #335 handshake, on the recording-loop thread.

        The decision itself is pure and tested (restart_signal.decide_hotkey_suspend);
        what is left here is dispatch, and one rule carries it: a post that fails
        leaves the state untouched, so the next tick tries again. The request file is
        never touched from here -- it belongs to the settings app, which takes it back
        on every way a capture ends, and the release holds for as long as it stands
        (D-031).

        Nothing in here may raise: the recording loop is the W-flow (VISION #1). Every
        helper is never-raise by contract and the manager calls are single Win32 posts.
        """
        if not self.hotkey_manager:
            return      # the loop starts before _register_hotkeys (run() order)
        action = restart_signal.decide_hotkey_suspend(
            restart_signal.signal_present(self._suspend_request_path),
            self._hotkeys_suspended)

        if action == "suspend":
            if self.hotkey_manager.suspend():
                self._hotkeys_suspended = True
                logger.info("Settings capture arming -- releasing the hotkeys",
                            extra=FILE_ONLY)
        elif action == "resume":
            if self.hotkey_manager.resume():
                self._hotkeys_suspended = False
                logger.info("Settings capture over -- registering the hotkeys again",
                            extra=FILE_ONLY)

    def recording_loop_thread(self):
        """Separate thread for audio recording loop"""
        logger.info("Recording loop thread STARTED", extra=FILE_ONLY)
        # Boost THIS thread's scheduling priority so capture keeps draining the
        # mic under CPU load (#72). Best-effort: any failure degrades to default
        # priority and never touches capture -- same guard philosophy as the
        # PTT/device-loss paths below. Must run on this thread: MMCSS
        # characterises the caller.
        _priority_token = _elevate_capture_thread_priority()
        loop_counter = 0
        last_log_time = 0
        last_signal_check = 0.0
        last_suspend_check = 0.0

        while self.running:
            loop_counter += 1

            # Wedge-guard liveness tick (#128): stamp every iteration so a loop
            # pinned in a wedged native audio call (record_chunk) stops updating
            # it, letting on_start_recording detect the freeze. monotonic() so a
            # wall-clock jump can neither fake a wedge nor mask one.
            self._recording_loop_last_tick = time.monotonic()

            # Push-to-talk gesture step (#66). Placed before the audio branch so a
            # START this tick begins capturing on this very iteration. No-op when
            # PTT is disabled. Guarded like the device-loss abort below: a buggy
            # PTT path must degrade to "PTT off", never kill the recording loop
            # (which would take the whole W-flow down -- VISION principle #1).
            try:
                self._ptt_tick()
            except Exception as ptt_err:
                logger.error(f"PTT tick failed, disabling push-to-talk: {ptt_err}",
                             exc_info=True)
                self._ptt = None

            # Log every 60 seconds for debugging (reduced from 5s to minimize log spam)
            current_time = time.time()
            if current_time - last_log_time > 60.0:
                logger.debug(f"Recording loop alive - Counter: {loop_counter}, is_recording: {self.audio_recorder.is_recording}")
                last_log_time = current_time

            # Settings-app restart request (#202), checked ~1 Hz on the MONOTONIC
            # clock -- like the wedge tick above, not the wall-clock heartbeat -- so a
            # backwards clock jump (VM resume, manual correction) can neither stall the
            # poll (leaving the settings app to time out on a healthy tool) nor race it.
            # Consume (atomic delete) then run the same clean shutdown as the exit
            # hotkey: the shutdown fires ONLY when this check actually removed the
            # file, so nothing can double-trigger. Runs whether or not a recording is
            # in flight -- the spec accepts the mid-recording case, salvage rescues the
            # audio and R re-transcribes after the restart (D-001). Not FILE_ONLY: one
            # calm console line before the window closes is the honest trace.
            now_mono = time.monotonic()
            if now_mono - last_signal_check > 1.0:
                last_signal_check = now_mono
                if restart_signal.consume_restart_signal(self._restart_signal_path):
                    logger.info("Restart requested by the settings app -- shutting down "
                                "for the relaunch")
                    self.stop_program(salvage_reason="restart request")
                    continue    # self.running is now False; the while condition ends the loop

            # Settings-app hotkey suspend (#335), same monotonic clock, its own
            # throttle: several times a second rather than once, because a human
            # gesture waits on this one -- the capture field stays unarmed until this
            # poll has released the hotkeys. Its own budget too, so neither poll can
            # change the other's timing.
            if now_mono - last_suspend_check > 0.15:
                last_suspend_check = now_mono
                self._hotkey_suspend_tick()

            # Process audio chunks while recording
            if self.audio_recorder.is_recording:
                self.audio_recorder.record_chunk()

            elif self.audio_recorder.recording_aborted:
                # Device-loss endgame (#49 layer 4): record_chunk() gave up
                # (mic gone, reinit failed). Consume the flag once and turn
                # the former zombie state into a saved recording.
                self.audio_recorder.recording_aborted = False
                try:
                    self._handle_recording_abort()
                except Exception as abort_err:
                    # Abort handling must never break the recording loop --
                    # without it the app cannot record again until restart.
                    logger.error(f"Device-loss abort handling failed: {abort_err}",
                                 exc_info=True)

            time.sleep(0.01)  # Small delay to prevent high CPU usage

        _restore_capture_thread_priority(_priority_token)
        logger.info("Recording loop thread STOPPED", extra=FILE_ONLY)

    def _handle_recording_abort(self):
        """Handle the device-loss endgame on the recording-loop thread (#49).

        Before this layer, a recording whose microphone died for good left a
        zombie state: is_recording False with the frames still in RAM, the
        next stop hotkey typing the PREVIOUS transcript and the next start
        wiping the frames. Now: end the live session, persist the captured
        audio via a short-lived worker (so the loop is free again if the user
        immediately starts a new recording), and arm the retry slot.

        Console output via logger.* -- this thread's pace matters whenever a
        new recording is already running.
        """
        logger.error("Microphone connection lost and could not be recovered -- recording ended.")
        self.output_manager.update_last_transcript("")  # this was the last recording (#353)

        # Don't touch a NEW session's live state: if the user already started
        # the next recording, _active_live_transcriber belongs to it; the old
        # session dies via Soniox's idle timeout. The alarm (#119) stays quiet then,
        # too: whoever records again has noticed.
        if not self.audio_recorder.is_recording:
            self.audio_recorder.play_alarm()
            live = self._active_live_transcriber
            self._active_live_transcriber = None
            if live is not None:
                live.cancel_session()

        frames = self.audio_recorder.take_aborted_frames()
        sidecar = self.audio_recorder.take_aborted_sidecar()
        duration = self.audio_recorder.get_audio_duration(frames)

        if not frames:
            if sidecar is not None:
                sidecar.discard()
            logger.error("Nothing was recorded. Start again in a few seconds; if that does not "
                         "help, reconnect the microphone.")
            return

        thread = threading.Thread(
            target=self._salvage_aborted_recording_thread,
            args=(frames, duration, sidecar),
            name=f"Salvage-{datetime.datetime.now().strftime('%H%M%S%f')}"
        )
        thread.daemon = True
        thread.start()
        self.active_threads.append(thread)  # so stop_program joins it on exit

    def _salvage_aborted_recording_thread(self, frames: List[bytes], duration: float, sidecar):
        """Worker for the device-loss endgame (#49): persist the salvaged
        frames via the normal archive path, drop the sidecar once archived,
        arm the retry slot and say plainly how to continue."""
        timestamp = self.get_unique_timestamp()
        try:
            # trim_end=False: no stop hotkey ended this recording, so there is
            # no click to cut -- the tail is real dictation (the startup
            # recovery skips the trim for the same reason).
            wav_path, mp3_path = self.audio_recorder.save_recording(frames, timestamp,
                                                                    trim_end=False)
            self.audio_recorder.cleanup_temp_files(wav_path, mp3_path)
            if sidecar is not None:
                sidecar.discard()
            archive = ARCHIVE_FOLDER / f"voice_{timestamp}.mp3"
            self._record_failed_slot(timestamp, duration)
            retry_key = self._show('retry_last_failed')
            # ERROR level on purpose: this IS an error state (file log unchanged);
            # the FAILED panel below is the console surface (#109), so these two
            # detail lines are file-only.
            logger.error(f"Audio captured so far was saved ({duration:.1f}s): {archive}",
                         extra=FILE_ONLY)
            logger.error(f"Reconnect your microphone, then press {retry_key} to transcribe it.",
                         extra=FILE_ONLY)
            self._emit_block(
                'device-loss',
                lambda ansi: console_ui.render_device_loss(
                    duration, self.transcriber.get_name(),
                    self._footer_keys(retry=True), ansi=ansi))
        except Exception as e:
            kept = (f" Partial audio kept for next-start recovery: {sidecar.path}"
                    if sidecar is not None else "")
            logger.error(f"Could not save the aborted recording: {e}.{kept}")

    # ===== COCKPIT CONSOLE (#109) =====

    def _emit_block(self, event, builder, detail=""):
        """Render and emit one designed console block (#109). Same contract as
        the old show_status_block (#37/#11): one pre-composed string through the
        console-only logger (serialized by the single QueueListener, atomic
        write, never the file log), one DEBUG breadcrumb to the file, never
        raises. `builder(ansi)` returns the ready-to-print lines.

        On a renderer fault a minimal one-line fallback still reaches the console
        -- in the Cockpit many former plain-text log lines are file-only, so a
        silent swallow could drop an entire FAILED panel (stability #1)."""
        try:
            lines = builder(ansi=_ANSI_ENABLED)
            console_logger.info("\n".join([""] + lines), extra={'raw_console': True})
            logger.debug(f"Status block: event={event} api={self.current_api}"
                         + (f" {detail}" if detail else ""))
        except Exception as e:
            logger.debug(f"Status block suppressed ({event}): {e}")
            try:
                console_logger.info(f"[{event}] -- display failed, details in {LOG_FILE.name}",
                                    extra={'raw_console': True})
            except Exception:
                pass

    def _notify_keyless(self):
        """Emit the calm keyless shop-window panel (#200) -- a dictation /
        self-test / switch / retry hotkey was pressed while no API key is
        configured. Safe on any thread (_emit_block only enqueues, #11); echoes
        the masthead's yellow guidance so the funnel to Settings stays coherent."""
        settings_key = self._show('open_settings')
        self._emit_block(
            'keyless',
            lambda ansi: console_ui.render_keyless_notice(
                settings_key, ansi=ansi))

    def _ticker(self, msg, error=False):
        """One [Seq:]-style progress line: dim on the console (red for the
        exhausted error state), a DEBUG copy to the file log. Replaces the raw
        print()s so designed blocks can never be torn apart mid-string (#11)."""
        try:
            console_logger.info(_style(msg, _BOLD, _RED) if error else _style(msg, _DIM),
                                extra={'raw_console': True})
            logger.debug(msg)
        except Exception:
            pass

    def _lineup_data(self):
        """MODEL lineup rows for the renderer: (label, descriptor, is_current,
        has_key, display_combo) in AVAILABLE_APIS order (labels/descriptors from
        #30). has_key is False when the engine's key env var is absent -> the
        renderer greys that row (#200). A keyless start has current_api None, so no
        row is current and every row is greyed (the shop-window masthead)."""
        def entry(a):
            e = API_DISPLAY.get(a)
            return (e["label"], e["descriptor"]) if e else (a, "")
        return [(*entry(a), a == self.current_api, engine_has_key(a), self._show(name))
                for name, a in ENGINE_ACTIONS.items()]

    def _lost_actions(self):
        """The actions whose combo another application already holds, read live
        off the manager (#340) -- empty before registration and on a full house.

        The D-029 toggle partner shares start_recording's registration (the plan
        drops it by name), so only start_recording can appear in the manager's
        list while both actions are equally dead. Expanding it here is what keeps
        the two consistent; the direction is one-way, since the partner has no
        registration of its own to lose."""
        manager = self.hotkey_manager
        if manager is None:
            return frozenset()
        lost = {name for _, name in manager.failed_registrations}
        if 'start_recording' in lost:
            partner = toggle_stop_action(HOTKEYS)
            if partner is not None:
                lost.add(partner)
        return frozenset(lost)

    def _lost_pairs(self):
        """[(action_name, display_combo)] of the lost actions in canonical order,
        carrying the CONFIGURED combos -- deliberately not via _show, which shows
        the placeholder for exactly these actions while this panel's whole job is
        to NAME them (#340). Iterating HOTKEYS keeps the canonical order (D-019)
        and picks up a D-029 partner's own entry, which holds the shared combo."""
        lost = self._lost_actions()
        return [(n, format_combo(HOTKEYS[n])) for n in HOTKEYS if n in lost]

    def _show(self, name):
        """The display combo of an action -- or the placeholder glyph while
        another application holds that combo (#340).

        Every runtime surface that offers a key as pressable goes through here, so
        this one branch is what keeps a dead combo from ever being offered as
        working -- grid, strips, footers and prose alike. The functional lanes
        never do: _wait_keys and the mis-trigger map read HOTKEYS directly (the
        #152 design), so the placeholder cannot reach a release-wait list or a
        key poll."""
        if name in self._lost_actions():
            return console_ui.LOST_KEY_GLYPH
        return format_combo(HOTKEYS[name])

    def _wait_keys(self, action):
        """The release-wait list of an action: the poll names of its EFFECTIVE
        combo, read from HOTKEYS at call time so a rebind propagates (#152).

        Unguarded on purpose, exactly like _show: a missing action or an
        unparseable combo cannot survive apply_hotkey_overrides, and every caller
        has already been through _show by the time it gets here."""
        return combo_keys(HOTKEYS[action])

    def _stop_debounce_elapsed(self, action):
        """True when `action`'s own stop is long enough ago for this press to be
        a deliberate insert-last-text rather than a lingering chord (#152).

        A slot no stop has written yet reads as elapsed. Time-based, so a dead
        recording loop can no longer leave an action's insert branch switched
        off (the old flags were cleared from that loop)."""
        last = self._stop_insert_debounce.get(action, 0.0)
        return time.time() - last > STOP_INSERT_DEBOUNCE_S

    def _pairs(self, names=None):
        """[(action_name, display_combo)] in canonical order -- HOTKEYS inherits
        DEFAULT_HOTKEYS' order via deepcopy (D-019), so no surface carries one of
        its own; `names` narrows to one box's actions without reordering them."""
        return [(n, self._show(n)) for n in HOTKEYS if names is None or n in names]

    def _footer_keys(self, retry=False):
        """The footer's [(action_name, display_combo)] pairs -- full combos, so the
        renderer derives the box's lead from exactly the keys the footer lists
        (D-019); it decides whether they show bare or in full. The four actions
        and their #115 reading order live in console_ui beside the words it
        renders them with (#290); the app supplies the combos."""
        names = (console_ui.FOOTER_ACTIONS_RETRY if retry
                 else console_ui.FOOTER_ACTIONS)
        return [(n, self._show(n)) for n in names]

    def _on_output_event(self, event, kind=None, seq=None, chars=None, sent=False,
                         reason=None, provider=None, inconclusive=False,
                         mode=None, truncated=False, cap=None, original_chars=None):
        """Map OutputManager completion events onto Cockpit strips/panels (#109).

        This is the on_task_complete callback (see OutputManager.__init__ for
        the contract). Runs on the OutputManager thread; the block emission
        only enqueues (#11), never raises into the output loop.

        Events:
            'inserted'  -- transcript inserted (OK strip); sent=True for the send flow.
            'ready'     -- Y flow: processed, waiting for a manual insert (WAITING).
            'failed'    -- kind='transcription' (FAILED panel; reason/provider/
                           inconclusive name why it failed, #159) or 'insertion'.
            'no_speech' -- clean-but-empty on every engine (NO SPEECH panel, #133).
        """
        try:
            # Never reached keyless (#200): no task is ever created without a
            # recording or self-test, both of which the keyless guards refuse
            # up front -- so self.transcriber is a real engine here.
            model = self.transcriber.get_name()
            # Negative sequence numbers are internal (immediate tasks: self-test,
            # insert-last) -- omit them from the user-facing strip.
            seq_shown = seq if (seq is not None and seq >= 0) else None

            if event == 'inserted':
                if mode == 'typing' and truncated:
                    # Typed insert hit the #7 length cap -> its own yellow strip.
                    self._emit_block(
                        'inserted-capped',
                        lambda ansi: console_ui.render_typed_capped(
                            cap, original_chars,
                            self._show('stop_recording_clipboard'), model,
                            self._footer_keys(), ansi=ansi),
                        detail=f"seq={seq} typed={chars} original={original_chars} cap={cap}")
                else:
                    self._emit_block(
                        'inserted',
                        lambda ansi: console_ui.render_ok_strip(
                            seq_shown, chars, sent, model, self._footer_keys(),
                            mode=mode, cap=cap, ansi=ansi),
                        detail=f"seq={seq} chars={chars} sent={sent} mode={mode}")
            elif event == 'ready':
                self._emit_block(
                    'ready',
                    lambda ansi: console_ui.render_waiting_strip(
                        seq_shown, chars,
                        self._pairs(['stop_recording_clipboard',
                                     'stop_recording_keyboard']),
                        ansi=ansi),
                    detail=f"seq={seq} chars={chars}")
            elif event == 'failed' and kind == 'insertion':
                self._emit_block(
                    'insert-failed',
                    lambda ansi: console_ui.render_insert_failed(
                        seq_shown,
                        self._pairs(['stop_recording_clipboard',
                                     'stop_recording_keyboard']),
                        model, self._footer_keys(), ansi=ansi),
                    detail=f"seq={seq}")
            elif event == 'failed':
                self._emit_block(
                    'transcription-failed',
                    lambda ansi: console_ui.render_transcription_failed(
                        seq_shown, model, self._footer_keys(retry=True),
                        self._show('open_settings'),
                        reason=reason, provider=provider, inconclusive=inconclusive,
                        ansi=ansi),
                    detail=f"seq={seq} reason={reason} provider={provider}")
            elif event == 'no_speech':
                # #133: a benign 'no speech found' verdict, not a failure -- no retry
                # hint, no retry hotkey. The recording is kept in history; a retry
                # cannot help. The open-history hotkey (#159) lets the user listen.
                open_key = self._show('open_history')
                self._emit_block(
                    'no-speech',
                    lambda ansi: console_ui.render_no_speech(
                        open_key, ansi=ansi),
                    detail=f"seq={seq}")
        except Exception as e:
            logger.debug(f"Status block dispatch failed ({event}): {e}")

    def _show_recovery_block(self, pending, newest_clean_exit, hotkeys_ok):
        """Prominent startup notice for salvaged recordings (#78, #106, #109, #114).

        Several origins feed this block through the merged retry pipeline: a hard
        kill mid-recording leaves a .partial sidecar that startup recovery (#49)
        converts to an archived MP3, and the persistent .needsretry marker (#114)
        re-arms anything else saved but never transcribed -- a clean-exit salvage
        (#106), an in-session transcription failure (#24), a transcription still
        running when the process ended (#259), or a device-loss salvage. All arm
        the retry hotkey; newest_clean_exit is True when the newest (R-targeted)
        entry is NOT a kill-recovered file (derived from its mp3 stem at the merge
        site, not list identity), so the panel tells a hard-kill rescue apart from
        a plain "saved but not transcribed". Rendered as the yellow-lamp RECOVERED
        panel, emitted last so it sits at the bottom of the scrollback. Never
        raises."""
        try:
            retry_key = self._show('retry_last_failed')
            _, newest_dur, newest_ts = pending[-1]
            when = (f"{newest_ts[:4]}-{newest_ts[4:6]}-{newest_ts[6:8]} "
                    f"{newest_ts[9:11]}:{newest_ts[11:13]}")
            n = len(pending)
            self._emit_block(
                'recovered',
                lambda ansi: console_ui.render_recovered_panel(
                    when, newest_dur, newest_clean_exit, hotkeys_ok,
                    str(ARCHIVE_FOLDER), retry_key, ansi=ansi),
                detail=f"count={n} newest={newest_ts} clean_exit={newest_clean_exit}")
        except Exception as e:
            logger.debug(f"Recovery status block suppressed: {e}")

    def _register_hotkeys(self) -> bool:
        """Register all hotkeys using Win32 RegisterHotKey API.

        Returns True only when every hotkey registered; a shortfall (a foreign
        app owns a combo, or a registration timeout) returns False so run()
        shows a panel matching reality instead of the READY masthead (#166)."""
        logger.info("Registering hotkeys via RegisterHotKey...", extra=FILE_ONLY)

        self.hotkey_manager = HotkeyManager()

        # #335: the ACK file is written and removed from the listener thread itself,
        # so its existence is a fact the settings app can arm its capture field on,
        # rather than an intention. Both edges lean the same way: it appears only
        # after the registrations are really gone and disappears before the first of
        # them comes back, so the file can lag the truth but never contradict it. The
        # listener already writes files (retry markers, every log line), and both
        # helpers swallow their own faults.
        self.hotkey_manager.on_suspended = lambda: restart_signal.acknowledge_hotkeys_suspended(
            self._suspend_ack_path)
        self.hotkey_manager.on_resuming = lambda: restart_signal.clear_signal(
            self._suspend_ack_path)

        # name -> callback; looked up, never iterated -- the registration order
        # (and with it the log's `Registered:` lines) comes from HOTKEYS, which
        # carries the canonical DEFAULT_HOTKEYS order (D-019). Indexing this map
        # is deliberate: a future action without a callback fails loudly here
        # rather than staying silently unregistered.
        callbacks = {
            'start_recording': self.on_start_recording,
            'stop_recording_clipboard': self.on_stop_recording_clipboard,
            'stop_recording_send': self.on_stop_recording_send,
            'stop_recording_no_insert': self.on_stop_recording_no_insert,
            'stop_recording_keyboard': self.on_stop_recording_keyboard,
            'cancel_recording': self.on_cancel_recording,
            'pause_recording': self.on_pause_recording,
            'retry_last_failed': self.on_retry_last_failed,
            'switch_api': self.on_switch_api,
            'open_history': self.on_open_history,
            'open_settings': self.on_open_settings,   # #164
            'test_transcription': self.on_test_transcription,
            'exit_program': self.on_exit_program,
        }
        callbacks.update((name, partial(self.select_engine, api))
                         for name, api in ENGINE_ACTIONS.items())

        # D-029: a toggle partner shares start_recording's combo, so the plan
        # drops it by name -- one registration for the shared combo, and an
        # expected_count that still means "every combo the user can press".
        partner = toggle_stop_action(HOTKEYS)
        if partner is not None:
            logger.info(f"Toggle pair (D-029): {self._show('start_recording')} both "
                        f"starts and stops ({partner}) -- registered once",
                        extra=FILE_ONLY)
        for hotkey_name, hotkey_str in hotkey_registration_plan(HOTKEYS):
            self.hotkey_manager.register(hotkey_str, callbacks[hotkey_name],
                                         name=hotkey_name)

        # Start the listener thread (blocks until registration is done)
        if not self.hotkey_manager.start():
            logger.error("Failed to start HotkeyManager", extra=FILE_ONLY)  # FAILED panel is the surface
            return False

        # File log keeps the full per-key wall (file-only); the console gets one
        # dim summary, or a visible WARNING when some keys were lost to another app
        # (#61/#109). The greppable success line (AGENTS heartbeat) and the True
        # verdict are both gated on a full house now (#166): a shortfall no longer
        # claims success nor shows READY -- it stays text-identical on the happy
        # path so the documented grep holds.
        registered = self.hotkey_manager.registered_count
        expected = self.hotkey_manager.expected_count
        summary = f"hotkeys: {registered}/{expected} registered -- full log: {LOG_FILE.name}"
        if registered == expected:
            logger.info("All hotkeys registered successfully via RegisterHotKey", extra=FILE_ONLY)
            logger.info(summary)
            return True
        logger.warning(summary)
        return False

    def _announce_hotkey_state(self, hotkeys_ok):
        """The startup verdict on the console (#109/#166/#340), and the one
        remedy the tool can offer by itself.

        A full house shows the masthead as it always was. A partial loss keeps
        every bit of that orientation -- the keys, the engine lineup, where
        history lives -- and changes three things: the READY invitation becomes
        the yellow SOME-KEYS-INACTIVE verdict, each lost key shows the placeholder
        in the grid (via _show), and a panel below names every lost combo with its
        action label. Then the settings app opens by itself: the stolen combo may
        well be open_settings, and the window is the way in either way. A total
        loss (0/N) is unchanged -- the red FAILED panel, no settings window; that
        case is almost always a second instance, which D-004's mutex refuses long
        before this runs.

        Split out of run() so the wiring is drivable off Windows -- there is no
        other way to see that the flag, the panel and the spawn really hang
        together (test_hotkey_shortfall_wiring.py)."""
        registered = self.hotkey_manager.registered_count if self.hotkey_manager else 0
        if not (hotkeys_ok or registered > 0):
            self._emit_block(
                'hotkeys-failed',
                lambda ansi: console_ui.render_hotkeys_failed(ansi=ansi))
            return

        # First Cockpit block (#109): the masthead -- wordmark, READY (or the
        # #340 verdict), the MODEL lineup, the KEYS grid, the history edge.
        # Keyless (#200) it also carries a yellow "enter a key in Settings"
        # guidance line under the greyed lineup; on a keyless start with a stolen
        # combo both yellow lines stand, each saying its own thing. Recovery gets
        # its own prominent panel after this one (#78).
        # The engine hotkeys stand in the lineup, not in the grid (D-038).
        keys = self._pairs(HOTKEYS.keys() - ENGINE_ACTIONS.keys())
        lineup = self._lineup_data()
        guidance = None
        if self._keyless:
            guidance = ("To enable dictation, enter an API key in Settings "
                        f"({self._show('open_settings')})")
        # #219: only an active valid defaults.api pin (DEFAULT_API_IS_EXPLICIT)
        # tags its engine's masthead row with a dim (default) -- the breadcrumb
        # back to Settings. Remember-mode and the built-in default show no tag.
        pinned_default = None
        if DEFAULT_API_IS_EXPLICIT:
            entry = API_DISPLAY.get(DEFAULT_API)
            pinned_default = entry["label"] if entry else DEFAULT_API
        self._emit_block(
            'startup',
            lambda ansi: console_ui.render_masthead(
                lineup, keys, str(HISTORY_FOLDER),
                self._show('switch_api'),
                self._show('start_recording'),
                guidance=guidance, with_wordmark=True,
                logo_lines=console_ui.ACTIVE_LOGO_MARK,
                pinned_default=pinned_default,
                version=VERSION_DISPLAY,
                keys_inactive=not hotkeys_ok,
                ansi=ansi))
        if hotkeys_ok:
            return

        # Which combos were lost is known only once a registration has run, so a
        # shortfall the manager never got to attribute (a wedged start() timeout)
        # shows the verdict without the panel rather than an empty one.
        lost = self._lost_pairs()
        if lost:
            self._emit_block(
                'hotkeys-stolen',
                lambda ansi: console_ui.render_hotkeys_stolen(lost, ansi=ansi),
                detail=f"lost={[n for n, _ in lost]}")
        # Best-effort, like every other spawn of it: a failure costs the
        # convenience, never the start -- the panel and the log carry the same
        # information. D-009's mutex is what keeps this to one window when the
        # keyless first-run wizard is already coming up.
        if self._launch_settings_app():
            logger.info("Hotkey shortfall -- opened the settings app so the lost "
                        "key(s) can be rebound (#340)", extra=FILE_ONLY)
        else:
            logger.error("Hotkey shortfall -- could not open the settings app")

    def _check_for_release(self):
        """Say so in the console if a newer release is out (#136, D-037). Runs in a daemon
        thread, so that neither the start nor the end of the tool waits for the network."""
        installed = release_check.installed_version(VERSION)
        if installed is None:
            return
        for wait in (0, RELEASE_CHECK_RETRY_S):
            time.sleep(wait)
            try:
                release = release_check.latest_release()
                break
            except Exception as e:
                # The type alone: the exception's text can quote the answer.
                logger.debug(f"Release check: no answer ({type(e).__name__})")
        else:
            return
        if release is None:
            logger.debug("Release check: the answer names no release")
            return
        latest = ".".join(map(str, release))
        logger.debug(f"Release check: the latest release is {latest}")
        key, shown = installed
        if (*release, 1) > key:
            self._emit_block(
                'new-release',
                lambda ansi: console_ui.render_update_notice(
                    latest, shown, release_check.LATEST_URL, ansi=ansi))

    def run(self):
        """Main application loop"""
        # Start status thread
        status_thread = threading.Thread(
            target=self.status_display_thread,
            daemon=True,
            name="StatusDisplay"
        )
        status_thread.start()

        # Start recording loop thread
        self.recording_thread = threading.Thread(
            target=self.recording_loop_thread,
            daemon=True,
            name="RecordingLoop"
        )
        self.recording_thread.start()

        # Read the persistent retry markers FIRST, before any sidecar is
        # converted below (#259). Clean-exit salvages (#106), in-session
        # failures, device-loss salvages (#114) and transcriptions the process
        # ended in the middle of (#259) join the same retry pipeline as the
        # hard-kill recoveries below -- all are audio saved but not transcribed.
        # Why first: a dictation's worker writes its marker before transcribing,
        # and push-to-talk -- driven by the recording thread started above --
        # can already record and finish a dictation while a large .partial
        # converts. Read after that conversion, such a fresh marker would pass
        # for a pending one: a false RECOVERED panel, the supersede prune below
        # dropping the marker of the very recording this start rescues, and the
        # retry slot pointing at a dictation still in flight. Read first, the
        # window shrinks to the few lines since the thread start. What is left:
        # a push-to-talk dictation that FAILS during the conversion keeps its
        # (newer) marker -- the prune below spares it and the next start offers
        # it -- but this start arms the older pending recording. Own try/except
        # so a fault in one source can never suppress the other.
        try:
            salvaged = recover_salvaged_recordings()
        except Exception as e:
            logger.error(f"Clean-exit salvage recovery failed: {e}", exc_info=True)
            salvaged = []

        # Convert sidecars left over from a crash (#49 layer 3). Placed
        # before hotkey registration on purpose: no hotkey recording can start
        # while this converts, and the retry slot is armed below before the
        # first keypress is possible. Push-to-talk, driven by the recording
        # thread started above, CAN already record here -- harmless: a live
        # recording's fresh sidecar is held by its writer's byte lock, which
        # this recovery probes and skips. The user-facing announcement is
        # deferred to a prominent block after READY (#78) so it can't be
        # scrolled off; only the progress print below stays here (main thread,
        # no hotkeys yet). A recovery failure must never block the start.
        try:
            try:
                # Best-effort probe: a file vanishing between glob and stat
                # (e.g. a second instance recovering it) must only cost this
                # hint line, never the recovery below.
                if any(p.stat().st_size > 10 * 1024 * 1024
                       for p in ARCHIVE_FOLDER.glob("voice_*.partial")):
                    self._ticker("Recovering unsaved recording, this may take a moment...")
            except OSError:
                pass
            recovered = recover_partial_files()
        except Exception as e:
            logger.error(f"Startup recovery failed: {e}", exc_info=True)
            recovered = []
        # Merge both untranscribed-audio sources into one retry pipeline, sorted
        # by timestamp (fixed-width, so lexicographic == chronological). The
        # markers were read before the conversion, so a freshly kill-recovered
        # file arrives only through recover_partial_files()'s return, with its
        # exact duration; the marker that recovery just wrote is first read on
        # the next start. The de-dup by archive path is therefore a no-op guard
        # now -- it was load-bearing while the read came second (#114) -- and
        # `recovered` stays listed first, so a timestamp tie orders as before.
        merged = sorted(recovered + salvaged, key=lambda t: t[2])
        pending, seen = [], set()
        for entry in merged:
            if entry[0] in seen:
                continue
            seen.add(entry[0])
            pending.append(entry)
        # Wording (#106): a kill-recovered _recovered stem reads "rescued after a
        # hard kill", everything else "saved but not transcribed". Derived from the
        # stem (not list identity) so it stays correct on the 2nd+ restart, when a
        # kill file is re-armed from its persistent marker rather than a .partial.
        # "Everything else" now spans clean-exit, in-session transcription
        # failure, device-loss salvage (#114) and a transcription the process
        # ended in the middle of (#259); the marker carries no origin, so the
        # panel's detail line is deliberately origin-neutral (just when/duration).
        newest_clean_exit = bool(pending) and not _RECOVERED_ARCHIVE_RE.match(
            Path(pending[-1][0]).name)
        newest_announced = False   # #134: hoisted into scope for the panel guard below
        if pending:
            # Arm the retry slot with the newest pending file (single-slot
            # semantics of #24: any later real failure simply overwrites it).
            # Built directly instead of via _record_failed_slot, whose path
            # reconstruction doesn't know the _recovered naming. Display is
            # deferred to _show_recovery_block after hotkey registration (#78);
            # arming stays here, before the first keypress is possible.
            newest = pending[-1]
            # #134: has this newest recording's RECOVERED panel already been shown on
            # an earlier start? An announced (_seen) marker re-arms Ctrl+Alt+R silently
            # instead of drawing the panel again. Probed before the supersede prune --
            # which never touches the newest marker anyway (strict '<'), so before or
            # after is equivalent; before is clearer.
            newest_announced = is_retry_marker_announced(newest[0])
            with self._last_failed_lock:
                self._last_failed = _FailedRecording(
                    archived_mp3_path=newest[0],
                    duration=newest[1],
                    origin_timestamp=newest[2],
                )
            # Single-slot supersede (#24/#114): keep only the newest marker so an
            # older recording can't resurrect on a later start. Audio is never
            # deleted -- only the older markers.
            delete_superseded_retry_markers(newest[2])

        # Register hotkeys
        hotkeys_ok = self._register_hotkeys()
        self._announce_hotkey_state(hotkeys_ok)

        # Recovery notice as its own prominent block, emitted last so it sits at
        # the bottom of the scrollback below READY and can't be scrolled off
        # (#78 -- the plain line above it was overlooked in the #59 test). The
        # retry slot was already armed above; this is display only. Reached from
        # both hotkey paths, so a failed registration still announces the rescue.
        # Shown only the first start after a failure (#134): declining to recover
        # is valid, so a still-present marker must not nag on every later start.
        if pending and not newest_announced:
            self._show_recovery_block(pending, newest_clean_exit, hotkeys_ok)
            # Mark this recording announced so the panel appears exactly once; every
            # later start arms Ctrl+Alt+R silently from the still-present marker.
            # Marking AFTER the display means even a swallowed renderer fault counts
            # as announced -- better than re-nagging on a persistent render fault
            # (the panel is already best-effort; _show_recovery_block never raises).
            mark_retry_marker_announced(pending[-1][0])

        if UPDATE_CHECK_ENABLED:
            threading.Thread(target=self._check_for_release, daemon=True,
                             name="ReleaseCheck").start()

        try:
            # Main loop - wait until running flag is set to False
            while self.running:
                time.sleep(0.1)

        except Exception as e:
            logger.critical(f"Unexpected error in main loop: {e}", exc_info=True)
            print(f"\nCRITICAL ERROR: {e}")
            print(f"Details in log file: {LOG_FILE}")

        finally:
            # Stop hotkey manager
            if hasattr(self, 'hotkey_manager') and self.hotkey_manager:
                try:
                    self.hotkey_manager.stop()
                    logger.info("HotkeyManager stopped", extra=FILE_ONLY)
                except Exception as e:
                    logger.warning(f"Error stopping HotkeyManager: {e}")

            self.cleanup()

    def cleanup(self):
        """Clean up resources"""
        logger.info("Cleaning up...")   # one dim console line (#109)

        # Salvage an in-flight recording (#49): covers Ctrl+C / Ctrl+Break,
        # where this is the first shutdown code that runs. After an
        # exit-hotkey shutdown the idempotency flag makes it a no-op.
        self._salvage_active_recording("shutdown")

        # Stop output manager
        self.output_manager.stop()

        # Clean up audio resources
        self.audio_recorder.cleanup()

        # Dim console + the last real file line (AGENTS heartbeat), but not quite the
        # process end: the file engines clean up at their provider in non-daemon
        # threads after the text is returned -- the ElevenLabs transcript delete
        # (#343), typically done ~2.5 s after its dictation, and the two Soniox
        # deletes (#345), ~0.3 s after it -- so the process, and its single-instance
        # mutex, can outlive this line and log those deletes' lines after it. On a dead
        # network that takes longer: each call's 5 s timeout applies per phase (connect,
        # send, read), not to the call as a whole, so each phase that hangs adds up to 5 s.
        logger.info("Program ended")
        logger.info("=" * 60, extra=FILE_ONLY)

        # Drain and stop the console QueueListener last, so the two lines above
        # still reach the terminal. stop() enqueues a sentinel via put_nowait; if
        # cmd Mark-Mode has filled the queue at exit this raises queue.Full -- swallow
        # it, the daemon listener dies with the process and the file log is already
        # complete.
        try:
            _console_queue_listener.stop()
        except Exception:
            pass


# ===== SINGLE-INSTANCE GUARD (#166) =====
# Global hotkeys are exclusive in Windows, so a second Thoughtborne would register
# zero hotkeys and run deaf -- most often an elevated copy started to dictate into
# an admin window while a normal one is already up. A named mutex, checked at the
# top of main(), lets the second start recognise the first and bow out. The handle
# is deliberately kept open for the whole process (never CloseHandle'd): the kernel
# frees the mutex on process death -- including a hard kill (#56) -- so a crash can
# never leave a stale lock behind. The existing second-instance defences (the
# sidecar lock, the migration-race guard, the recovery probe) stay load-bearing:
# after a crash the mutex is free and the restart is an ordinary single instance.
_INSTANCE_MUTEX_HANDLE = None


def _second_instance_running() -> bool:
    """True if another Thoughtborne instance already holds the single-instance
    mutex (#166). Fail-open in every uncertain case -- a non-Windows platform, a
    NULL handle for an unexpected reason, any exception -> False, so a guard fault
    can never block a legitimate start. The developer opt-out
    (THOUGHTBORNE_ALLOW_SECOND_INSTANCE, read from `.env` -- D-017) likewise always
    returns False -- this copy is meant to run alongside -- but, unlike those
    short-circuits, it still creates and holds the mutex so a *later* normal
    instance recognises it and refuses. Both ERROR_ALREADY_EXISTS and
    ERROR_ACCESS_DENIED count as "already running": a mutex created by an elevated
    (high-integrity) first instance denies a medium-integrity second one's open with
    ACCESS_DENIED rather than ALREADY_EXISTS, and that elevation pair is the main
    case, not an edge."""
    if os.name != 'nt':
        return False
    # Developer opt-out for running a second copy for non-hotkey work (#166). The
    # value comes from the install directory's .env through config's one reader
    # (D-017); a shell or Windows variable of this name is not consulted. This copy
    # always starts, but it does NOT early-return: it still creates and holds the
    # mutex below, so a *later* normal instance recognises this one and refuses.
    # Without that, the opt-out copy would leave the name free and the next normal
    # start would run on deaf without hotkeys -- the very bug the guard shuts (D-004).
    if ALLOW_SECOND_INSTANCE:
        logger.info("Single-instance guard bypassed via THOUGHTBORNE_ALLOW_SECOND_INSTANCE",
                    extra=FILE_ONLY)
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
        advapi32 = ctypes.WinDLL('advapi32', use_last_error=True)

        ERROR_ALREADY_EXISTS = 183
        ERROR_ACCESS_DENIED = 5

        class SECURITY_ATTRIBUTES(ctypes.Structure):
            _fields_ = [("nLength", wintypes.DWORD),
                        ("lpSecurityDescriptor", wintypes.LPVOID),
                        ("bInheritHandle", wintypes.BOOL)]

        # Permissive security descriptor so a medium-integrity second process can
        # open a mutex an elevated first one created: the DACL grants Everyone (WD)
        # generic-all, and a Low mandatory label (LW, no-write-up) drops the
        # object's integrity barrier. This is the belt; the ACCESS_DENIED handling
        # below is the suspenders (the mandatory-label policy can still deny a
        # medium->high open even with a perfect DACL).
        advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
        advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD,
            ctypes.POINTER(wintypes.LPVOID), ctypes.POINTER(wintypes.ULONG)]
        psd = wintypes.LPVOID()
        sddl = "D:(A;;GA;;;WD)S:(ML;;NW;;;LW)"
        sd_ok = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl, 1, ctypes.byref(psd), None)   # 1 = SDDL_REVISION_1

        sa = SECURITY_ATTRIBUTES()
        sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
        # Store the raw address (int), not the c_void_p wrapper -- assigning an int
        # to a c_void_p field is unambiguous; None -> default SD (still caught by
        # the ACCESS_DENIED fallback below).
        sa.lpSecurityDescriptor = psd.value if sd_ok else None
        sa.bInheritHandle = False

        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = [
            ctypes.POINTER(SECURITY_ATTRIBUTES), wintypes.BOOL, wintypes.LPCWSTR]
        # Fixed, not path-derived (a second copy on disk is still a second
        # instance), and session-scoped (no Global\ prefix): it matches the
        # session/desktop scope of global hotkeys, so two Windows users each keep
        # their own instance while the same-session elevation pair is still caught.
        # The name lives in restart_signal (single source) so the settings app's
        # #202 liveness probe can never drift from what we create here.
        name = restart_signal.TOOL_MUTEX_NAME
        ctypes.set_last_error(0)        # make the get_last_error() below self-contained
        handle = kernel32.CreateMutexW(ctypes.byref(sa), False, name)
        err = ctypes.get_last_error()   # read immediately (use_last_error=True)

        if sd_ok and psd:
            kernel32.LocalFree.argtypes = [wintypes.LPVOID]
            kernel32.LocalFree.restype = wintypes.LPVOID
            kernel32.LocalFree(psd)     # the SD was copied into the kernel object

        if not handle:
            # Could not even open the name -- on the same session almost certainly
            # ACCESS_DENIED from a higher-integrity owner, i.e. already running.
            if err == ERROR_ACCESS_DENIED:
                # The opt-out copy starts regardless (never a second instance to
                # refuse); a normal one treats a denied open as "already running".
                return not ALLOW_SECOND_INSTANCE
            logger.warning(f"Single-instance guard: CreateMutexW failed (err {err}); "
                           f"starting anyway", extra=FILE_ONLY)   # fail-open
            return False

        # We hold a handle. Keep it for the whole process (see the module note) --
        # in the opt-out case too, so a later normal instance sees this copy.
        global _INSTANCE_MUTEX_HANDLE
        _INSTANCE_MUTEX_HANDLE = handle
        if ALLOW_SECOND_INSTANCE:
            # Opt-out means "run a second copy", not "refuse if one exists": this
            # instance is never the one to bow out, whatever ERROR_* reports.
            return False
        return err in (ERROR_ALREADY_EXISTS, ERROR_ACCESS_DENIED)
    except Exception as e:
        logger.warning(f"Single-instance guard errored ({e}); starting anyway", extra=FILE_ONLY)
        return False   # fail-open, always


def _refuse_second_instance():
    """Show the calm ALREADY-RUNNING notice (#166) for a few seconds, then exit 0
    so Thoughtborne.bat closes the window by itself (:done_clean). The notice is
    console-only, so the file log keeps exactly the one FILE_ONLY line below -- no
    phantom "starting"/"Program ended" pair (both fall out of the early exit, so
    the AGENTS running-check on the real instance is never misled)."""
    logger.info("Second instance refused: Thoughtborne already running", extra=FILE_ONLY)
    try:
        lines = console_ui.render_already_running(ansi=_ANSI_ENABLED)
        # Console-only (console_logger has no file handler); the sleep gives the
        # QueueListener daemon time to drain the panel before the process exits.
        console_logger.info("\n".join([""] + lines), extra={'raw_console': True})
    except Exception as e:
        logger.debug(f"Already-running notice render failed: {e}")
        print("\nThoughtborne is already running in another window -- closing.")
    time.sleep(4)
    sys.exit(0)   # 0 -> Thoughtborne.bat :done_clean closes the window silently


def _clear_stale_suspend_signals(base_dir):
    """The clean signal slate of a start (#335, D-031): remove whatever suspend
    request or ACK an earlier run left beside the project files.

    Best-effort by design. A leftover that will not go (a lock, permissions) costs
    one warning naming the file, and the start goes on: a request still lying there
    releases this fresh instance's hotkeys on its first poll, and with no timer left
    to end a suspend, that line is how the user finds out why. `clear_signal` answers False
    for "was not there" and for "would not go" alike, hence the second look. Never
    raises -- it runs before main()'s own try block.
    """
    for stale in (restart_signal.suspend_request_path(base_dir),
                  restart_signal.suspend_ack_path(base_dir)):
        if restart_signal.clear_signal(stale):
            logger.info(f"Stale hotkey-suspend signal cleared at startup ({stale.name})",
                        extra=FILE_ONLY)
        elif restart_signal.signal_present(stale):
            # Deliberately not FILE_ONLY: a stuck request is the one start that comes
            # up deaf behind a READY masthead listing the keys it will not answer to
            # (the "All hotkeys registered" line is file-only), so it owes the console
            # a line of its own.
            logger.warning("Leftover hotkey-suspend signal could not be removed at "
                           f"startup: {stale} -- if the hotkeys do not respond, delete "
                           "that file by hand; they come back within a second")


def main():
    """Main entry point"""
    # Single-instance guard (#166): refuse a second, deaf start up front -- before
    # any migration, the recording loop, or hotkey registration -- so a second
    # (often elevated) instance can't run without hotkeys and still grab the mic
    # via push-to-talk. Shows a calm notice, then exits 0.
    if _second_instance_running():
        _refuse_second_instance()   # renders the notice, then sys.exit(0)

    # Stale restart-signal guard (#202): clear any leftover signal before the
    # recording loop can honor it. Placed right after the instance guard, for three
    # reasons: a refused second instance exits above, so it can never eat a live
    # instance's signal; the loop that honors the signal starts far below in run();
    # and it is load-bearing beyond the dead-run case -- if the user exits the tool
    # manually in the ~1 s before the loop consumes a fresh signal, the settings app
    # relaunches and THIS clear stops the new instance from shutting itself back down.
    if restart_signal.consume_restart_signal(restart_signal.signal_path(SCRIPT_DIR)):
        logger.info("Stale restart signal cleared at startup", extra=FILE_ONLY)

    # Stale hotkey-suspend guard (#335), for the same reason one line up: whatever a
    # crash during a capture left behind -- the request, the ACK, or both -- is a lie
    # about this fresh process. A leftover request would release the new instance's
    # hotkeys on its first poll, and since no timer ends a suspend (D-031) they would
    # stay released; a leftover ACK would tell the settings app they are already
    # released when they are not. Clearing both is what makes this restart the full
    # recovery from a settings app that died mid-capture.
    _clear_stale_suspend_signals(SCRIPT_DIR)

    # Map Ctrl+Break to KeyboardInterrupt instead of instant process death so
    # the run()-finally -> cleanup() path can salvage an active recording
    # (#49). SIGBREAK exists on Windows only, hence the AttributeError guard.
    try:
        signal.signal(signal.SIGBREAK, signal.default_int_handler)
    except AttributeError:
        pass

    # "Program ended" is emitted once by cleanup() (dim console + file, the
    # AGENTS heartbeat), which run()'s finally reaches on every normal and
    # Ctrl+C/Ctrl+Break exit -- so no print here (that was the #10 doubling).
    # The except branches only run after cleanup() has stopped the listener, so
    # their remaining feedback is print() (the only working console channel).
    try:
        replay_import_warnings()   # import-time config warnings -> log + console (#206)
        migrate_legacy_archives()  # legacy voice_archive/ + text_archive/ -> history/ (#50)
        app = ThoughtborneApp()
        app.run()
    except KeyboardInterrupt:
        logger.info("Program interrupted by user")
        print("\nProgram interrupted")
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        print(f"\nFATAL ERROR: {e}")
        print(f"Details in log file: {LOG_FILE}")


if __name__ == "__main__":
    main()
