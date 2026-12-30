"""
Output Handler Module

This module manages text output and clipboard operations including:
- Sequential text output queue management
- Keyboard and clipboard text insertion
- Thread-safe output coordination
- Send-after-insert functionality (press Enter to send messages)
- Auto-insert toggle (process only, insert later)

Windows Adaptations:
- Uses keyboard module for keyboard.write() and keyboard.send() (text output)
- Active modifier key polling with GetAsyncKeyState via is_key_pressed() (hook-free)

What the two insert routes send is what D-030's hotkey rejection set rests on:
the clipboard route sends a REAL Ctrl+V (keyboard.send), which is why plain
`ctrl+v` cannot be bound as a hotkey -- a binding swallows this very paste. The
typed route is hotkey-transparent: keyboard.write() with no `exact` argument
injects each character as a KEYEVENTF_UNICODE event on Windows, which no
RegisterHotKey binding matches, so no letter or digit needs rejecting. Passing
exact=False here, or typing through virtual-key events, would widen the set of
combos hotkey_parse.combo_rejection_reason has to reject.
"""

import time
import logging
import threading
import ctypes
from ctypes import wintypes
import keyboard
import pyperclip
from hotkey_manager import is_key_pressed
import pyautogui
# pyautogui is here for a single keystroke: the Enter press after an insert. Its
# corner fail-safe aborts runaway mouse automation, which this tool never runs --
# what it actually did was raise on that Enter press whenever the pointer happened
# to rest in a screen corner, so the insertion handler reported an insert that had
# already landed as a red failure (#241). And it sleeps PAUSE (0.1 s by default)
# after every call, which after the Enter only held back the console's report and
# the next insert (#345).
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0
from dataclasses import dataclass
from typing import Optional, Dict, Deque, List
from collections import deque

from config import (
    TRANSCRIPT_HISTORY_SIZE, OUTPUT_QUEUE_TIMEOUT,
    CLIPBOARD_RESTORE_DELAY, FILE_ONLY
)
from typed_cap import cap_typed_text, TYPED_INSERT_CAP

logger = logging.getLogger('Thoughtborne.OutputHandler')


# ===== CLIPBOARD/FOCUS DIAGNOSTICS (#29) =====
# Observation only, DEBUG/file-only. Private WinDLL instances so the
# argtypes/restype below can't interfere with the cached ctypes.windll
# function objects that pyperclip / keyboard / pyautogui configure.
_diag_user32 = ctypes.WinDLL("user32", use_last_error=True)
_diag_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

_diag_user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
_diag_user32.GetClipboardOwner.restype = wintypes.HWND
_diag_user32.GetOpenClipboardWindow.restype = wintypes.HWND
_diag_user32.GetForegroundWindow.restype = wintypes.HWND
_diag_user32.CountClipboardFormats.restype = ctypes.c_int
_diag_user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
_diag_user32.GetClassNameW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int]
_diag_user32.GetWindowTextW.argtypes = [wintypes.HWND, ctypes.c_wchar_p, ctypes.c_int]
_diag_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_diag_kernel32.OpenProcess.restype = wintypes.HANDLE
_diag_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_diag_kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_wchar_p, ctypes.POINTER(wintypes.DWORD)
]
_diag_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

# Formats worth distinguishing: text vs image (BITMAP/DIB synthesized pair)
# vs copied files (HDROP)
_DIAG_CF_CHECKS = ((13, "UNICODETEXT"), (2, "BITMAP"), (8, "DIB"), (15, "HDROP"))

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _describe_hwnd(hwnd) -> str:
    """Best-effort 'class|title|process' description of a window handle.

    Cross-process GetWindowTextW reads the cached title (no SendMessage),
    so this cannot hang on an unresponsive window.
    """
    if not hwnd:
        return "none"
    try:
        cls_buf = ctypes.create_unicode_buffer(64)
        _diag_user32.GetClassNameW(hwnd, cls_buf, 64)
        title_buf = ctypes.create_unicode_buffer(64)
        _diag_user32.GetWindowTextW(hwnd, title_buf, 64)
        pid = wintypes.DWORD()
        _diag_user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = "?"
        hproc = _diag_kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value
        )
        if hproc:
            try:
                path_buf = ctypes.create_unicode_buffer(260)
                size = wintypes.DWORD(260)
                if _diag_kernel32.QueryFullProcessImageNameW(
                    hproc, 0, path_buf, ctypes.byref(size)
                ):
                    exe = path_buf.value.rsplit("\\", 1)[-1]
            finally:
                _diag_kernel32.CloseHandle(hproc)
        title = title_buf.value[:30]
        return f"[{cls_buf.value}|{title}|{exe}]"
    except Exception:
        return "[?]"


def _clipboard_diag(tag: str) -> None:
    """Log one clipboard/focus snapshot line. Never raises.

    All queries are non-invasive: none of them open the clipboard, so the
    diagnostics cannot themselves contribute to an ownership race.
    """
    try:
        seq = _diag_user32.GetClipboardSequenceNumber()
        owner = _describe_hwnd(_diag_user32.GetClipboardOwner())
        holder = _describe_hwnd(_diag_user32.GetOpenClipboardWindow())
        fg = _describe_hwnd(_diag_user32.GetForegroundWindow())
        fmt_count = _diag_user32.CountClipboardFormats()
        fmts = ",".join(
            name for cf, name in _DIAG_CF_CHECKS
            if _diag_user32.IsClipboardFormatAvailable(cf)
        )
        logger.debug(
            f"[CLIPDIAG {tag}] seq={seq} formats={fmt_count}({fmts}) "
            f"owner={owner} held_open_by={holder} foreground={fg}"
        )
    except Exception as e:
        logger.debug(f"[CLIPDIAG {tag}] diagnostics failed: {e}")


def _diag_sample_window(label: str, duration_seconds: float) -> None:
    """Busy-sample holder/foreground/seq for `duration_seconds` in ~5 ms steps,
    logging changes only.

    Round-1 diagnostics showed clean snapshots at every fixed measuring point
    even on failing pastes, so whatever interferes must be transient within
    the windows between them. Effective resolution is bounded by the OS sleep
    granularity (~1-15 ms); total duration is kept exact via the deadline.
    """
    try:
        prev_holder = _diag_user32.GetOpenClipboardWindow()
        prev_fg = _diag_user32.GetForegroundWindow()
        prev_seq = _diag_user32.GetClipboardSequenceNumber()
    except Exception:
        time.sleep(duration_seconds)
        return
    start = time.perf_counter()
    deadline = start + duration_seconds
    changes = 0
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            break
        time.sleep(min(0.005, remaining))
        try:
            holder = _diag_user32.GetOpenClipboardWindow()
            fg = _diag_user32.GetForegroundWindow()
            seq = _diag_user32.GetClipboardSequenceNumber()
        except Exception:
            break
        offset_ms = (time.perf_counter() - start) * 1000
        if holder != prev_holder:
            logger.debug(
                f"[CLIPDIAG {label} +{offset_ms:.0f}ms] "
                f"holder -> {_describe_hwnd(holder)}"
            )
            prev_holder = holder
            changes += 1
        if fg != prev_fg:
            logger.debug(
                f"[CLIPDIAG {label} +{offset_ms:.0f}ms] "
                f"foreground -> {_describe_hwnd(fg)}"
            )
            prev_fg = fg
            changes += 1
        if seq != prev_seq:
            logger.debug(
                f"[CLIPDIAG {label} +{offset_ms:.0f}ms] seq {prev_seq} -> {seq}"
            )
            prev_seq = seq
            changes += 1
    if changes == 0:
        logger.debug(
            f"[CLIPDIAG {label}] no holder/foreground/seq change "
            f"in {duration_seconds * 1000:.0f}ms window"
        )


class _GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


_diag_user32.GetGUIThreadInfo.argtypes = [wintypes.DWORD, ctypes.POINTER(_GUITHREADINFO)]
_diag_user32.SendMessageTimeoutW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
    wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t),
]
_diag_user32.SendMessageTimeoutW.restype = ctypes.c_size_t

_WM_GETTEXTLENGTH = 0x000E
_SMTO_ABORTIFHUNG = 0x0002


def _diag_focus_window():
    """hwnd that actually has keyboard focus in the foreground GUI thread.

    GetForegroundWindow only names the top-level window; the keystroke lands
    in this child (e.g. the Scintilla control inside Notepad++).
    """
    try:
        info = _GUITHREADINFO()
        info.cbSize = ctypes.sizeof(_GUITHREADINFO)
        if _diag_user32.GetGUIThreadInfo(0, ctypes.byref(info)):
            return info.hwndFocus
    except Exception:
        pass
    return None


def _diag_text_length(hwnd):
    """Text length of a window via WM_GETTEXTLENGTH, or None.

    SendMessageTimeout with SMTO_ABORTIFHUNG so an unresponsive target
    cannot stall the output thread. Edit controls, RichEdit and Scintilla
    all answer this; before/after comparison is ground truth for whether
    a paste actually landed (#29).
    """
    if not hwnd:
        return None
    try:
        result = ctypes.c_size_t(0)
        ok = _diag_user32.SendMessageTimeoutW(
            hwnd, _WM_GETTEXTLENGTH, 0, 0, _SMTO_ABORTIFHUNG, 100,
            ctypes.byref(result),
        )
        if not ok:
            return None
        return result.value
    except Exception:
        return None


def _window_class(hwnd) -> str:
    """Window class name, or '' if unavailable."""
    if not hwnd:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(64)
        _diag_user32.GetClassNameW(hwnd, buf, 64)
        return buf.value
    except Exception:
        return ""


# ===== NOTEPAD++ STALE-PASTE-GATE WORKAROUND (#29) =====
# Notepad++ caches its paste-enabled state (checkClipboard -> SCI_CANPASTE ->
# enableCommand(IDM_EDIT_PASTE)) and registers no clipboard listener. With an
# image or copied file on the clipboard the cached state is "paste disabled";
# our pyperclip text copy goes unnoticed, and since Ctrl+V is an accelerator
# on that menu command, Win32 swallows the keystroke entirely (disabled menu
# item => no WM_COMMAND, no beep). Known upstream as notepad-plus-plus#16456
# (internal copy/cut only, v8.8); the external-clipboard case is #18118, fixed
# upstream by a clipboard listener in 331ace4f (not yet released) — this nudge
# stays until that ships and propagates (removal tracked in thoughtborne #71).
# The full analysis is maintainer-local; the CHANGELOG entry for #29 carries
# the summary and the upstream reference.
#
# The cure N++ itself uses on window activation: SCI_SETXOFFSET triggers an
# unconditional SCN_UPDATEUI, whose handler re-runs checkClipboard(). Setting
# the offset to its current value is therefore a side-effect-free nudge that
# re-enables paste now that our text is on the clipboard.

_SCI_SETXOFFSET = 2397
_SCI_GETXOFFSET = 2398

# Classes whose WM_GETTEXTLENGTH answer reflects the real document, making
# "length unchanged" trustworthy evidence that a paste did not land. Custom-
# rendered targets (browsers etc.) fall through to DefWindowProc and answer
# with the (constant) window-title length — never retry on those, a landed
# paste would be invisible and the retry would paste twice.
_TEXT_CONTROL_CLASSES = frozenset({
    "Scintilla", "Edit", "RichEdit20W", "RichEdit20A", "RICHEDIT50W",
    "RichEditD2DPT",
})

# Extra time a trusted control gets when its length still looks unchanged at the
# first read, CLIPBOARD_RESTORE_DELAY after Ctrl+V; only an unchanged second read
# counts as "did not land" -- before the retry, and again after it.
_PASTE_REMEASURE_DELAY = 0.25


def _nudge_scintilla_updateui(hwnd) -> None:
    """Re-trigger the target Scintilla's SCN_UPDATEUI (hang-safe, no-op on error)."""
    try:
        offset = ctypes.c_size_t(0)
        ok = _diag_user32.SendMessageTimeoutW(
            hwnd, _SCI_GETXOFFSET, 0, 0, _SMTO_ABORTIFHUNG, 100,
            ctypes.byref(offset),
        )
        if not ok:
            logger.debug("Scintilla nudge skipped: SCI_GETXOFFSET unanswered")
            return
        dummy = ctypes.c_size_t(0)
        _diag_user32.SendMessageTimeoutW(
            hwnd, _SCI_SETXOFFSET, offset.value, 0, _SMTO_ABORTIFHUNG, 100,
            ctypes.byref(dummy),
        )
        logger.debug(
            f"Scintilla nudge sent (SCI_SETXOFFSET {offset.value}) to "
            f"{_describe_hwnd(hwnd)} so the target re-checks the clipboard (#29)"
        )
    except Exception as e:
        logger.debug(f"Scintilla nudge failed: {e}")


@dataclass
class TranscriptionTask:
    """Represents a transcription task in the output queue"""
    sequence_number: int
    timestamp: str
    transcript: Optional[str] = None
    is_complete: bool = False
    is_error: bool = False
    is_immediate: bool = False  # For "insert last text" functionality
    use_clipboard: bool = False  # Whether to use clipboard for insertion
    wait_for_key_release: bool = False  # Whether to wait for key release before inserting
    trigger_keys: Optional[List[str]] = None  # Which keys to wait for
    auto_insert: bool = True  # Whether to automatically insert text (False = only save for later)
    send_after_insert: bool = False  # Whether to press Enter after inserting (for sending messages)
    no_speech: bool = False  # Empty on every engine -> honest "no speech" verdict, not a failure (#133)
    error_reason: Optional[str] = None  # Coarse failure category on a FAILED task (#138); rendered by #159
    error_provider: Optional[str] = None  # Short engine family that produced the failure (#159): "Soniox"/"Groq"
    error_inconclusive: bool = False  # Soniox-Live async file lane ran empty with >=1 errored stage, minus a conclusive auth reject -> "came back empty" on the FAILED panel (#159)


@dataclass
class _InsertOutcome:
    """Result of _insert_text_via_clipboard. Richer than the old bool so a
    paste-failure fallback to typing (which caps, #7) can report what it typed."""
    success: bool
    typed_fallback: bool = False   # clipboard failed -> we typed instead
    truncated: bool = False        # the typed fallback was capped (#7)
    typed_chars: int = 0           # chars actually typed (body + notice)
    original_chars: int = 0        # full transcript length before the cap


class OutputManager:
    """Manages sequential text output and clipboard operations"""

    def __init__(self, on_task_complete_callback=None):
        """
        Initialize the output manager

        Args:
            on_task_complete_callback: Optional event callback, invoked from the
                output thread when a task finishes (#37). Keyword contract:
                  callback(event='inserted', seq=..., chars=..., sent=...,
                           mode='typing'|None, truncated=<bool>, cap=<int|None>,
                           original_chars=<int|None>)
                      -- transcript inserted; sent=True when Enter was pressed
                         afterwards (the send flow). mode='typing' when the text
                         was typed (keyboard.write), which is length-capped (#7):
                         chars is what was typed, cap the ceiling, original_chars
                         the full length, truncated=True when it was cut. Clipboard
                         inserts omit these extra fields (mode absent).
                  callback(event='ready', seq=..., chars=...)
                      -- Y flow: processed but NOT inserted, waiting for the user
                  callback(event='failed', kind='transcription'|'insertion', seq=...)
                      -- nothing was inserted; a transcription failure also carries
                         reason=<coarse category #138> / provider=<"Soniox"|"Groq">
                         / inconclusive=<Soniox-Live empty-lane, #159>, so the
                         FAILED panel can say why (all None/False on an
                         uncategorized failure)
                Must not block: it runs inline in the sequential output loop.
        """
        self.output_queue: Dict[int, TranscriptionTask] = {}
        self.output_queue_lock = threading.Lock()
        self.output_condition = threading.Condition(self.output_queue_lock)
        # True from the moment a task is popped for output until it is fully handled
        # (#196). Read by has_pending_output() under output_queue_lock; set only by
        # the single output thread while it holds that lock, so it needs no counter --
        # one task is inserted at a time. Covers the pop->paste tail that the tool's
        # processing_counter no longer does (the counter drops at add_task time).
        self._inserting = False
        self.on_task_complete = on_task_complete_callback

        self.next_sequence_to_output = 0
        self.sequence_counter = 0
        self.sequence_lock = threading.Lock()

        # Separate counter for immediate tasks (negative sequence numbers)
        self.immediate_counter = 0
        self.immediate_lock = threading.Lock()

        # What a stop key inserts outside a recording: the text of the recording
        # numbered last, or "" while that one has none (#353).
        self.last_transcript = ""       # guarded by sequence_lock

        self.transcript_history: Deque[str] = deque(maxlen=TRANSCRIPT_HISTORY_SIZE)
        self.history_lock = threading.Lock()

        self.keyboard_lock = threading.Lock()
        self.running = True

        # Start output manager thread
        self.output_thread = threading.Thread(
            target=self._output_manager_thread,
            daemon=True,
            name="OutputManager"
        )
        self.output_thread.start()
        logger.info("Output manager initialized and started", extra=FILE_ONLY)

    def get_next_sequence_number(self) -> int:
        """Number a recording that is about to go to an engine (thread-safe). It is
        the last recording from here on, so the text of the one before is dropped."""
        with self.sequence_lock:
            current = self.sequence_counter
            self.sequence_counter += 1
            self.last_transcript = ""
            return current

    def get_next_immediate_sequence_number(self) -> int:
        """Get the next immediate sequence number (negative, thread-safe)"""
        with self.immediate_lock:
            self.immediate_counter -= 1
            return self.immediate_counter

    def add_task(self, task: TranscriptionTask):
        """Add a task to the output queue"""
        with self.output_condition:
            self.output_queue[task.sequence_number] = task
            self.output_condition.notify()

    def has_pending_output(self) -> bool:
        """True while a completed transcript is queued for insertion or an insert is
        in flight (#196). Lets the tool widen its 'ignore Ctrl+Alt+G' window past the
        recording itself to the transcribe-and-insert tail, so a settings window
        can't open and steal the paste's focus target. `any(is_complete)` because an
        incomplete task is still in transcription -- already covered by the tool's
        processing_counter; what this adds is the completed-but-not-yet-popped task
        and, via _inserting, the popped-but-not-yet-pasted one. Read under the queue
        lock; the output thread only mutates _inserting while holding the same lock."""
        with self.output_queue_lock:
            if self._inserting:
                return True
            return any(t.is_complete for t in self.output_queue.values())

    def update_last_transcript(self, text: str, sequence_number: Optional[int] = None):
        """Update the last transcript (thread-safe). A text given with the number of
        its recording counts only while no newer recording has been numbered."""
        with self.sequence_lock:
            if sequence_number in (None, self.sequence_counter - 1):
                self.last_transcript = text

        with self.history_lock:
            self.transcript_history.append(text)

    def get_last_transcript(self) -> str:
        """Get the last transcript (thread-safe)"""
        with self.sequence_lock:
            return self.last_transcript

    def insert_last_transcript(self, use_clipboard: bool = False, wait_for_keys: List[str] = None, send_after_insert: bool = False) -> bool:
        """Insert the last transcript via the queue. Returns False when there is none."""
        transcript = self.get_last_transcript()

        if transcript:
            mode = "Clipboard" if use_clipboard else "Keyboard"
            send_info = " + Send" if send_after_insert else ""
            # Use negative sequence number for immediate tasks
            seq_num = self.get_next_immediate_sequence_number()
            logger.debug(f"Inserting last text via queue (Seq: {seq_num}, Length: {len(transcript)}, Mode: {mode}{send_info})")

            task = TranscriptionTask(
                sequence_number=seq_num,
                timestamp=time.strftime('%Y%m%d_%H%M%S'),
                transcript=transcript,
                is_complete=True,
                is_immediate=True,
                use_clipboard=use_clipboard,
                wait_for_key_release=(wait_for_keys is not None),
                trigger_keys=wait_for_keys,
                send_after_insert=send_after_insert
            )
            self.add_task(task)
        return bool(transcript)

    def _ensure_no_modifiers_pressed(self, max_wait=2.0):
        """
        Wait until no modifier keys are pressed

        Does NOT send any key events - only waits for the user to release naturally.
        Uses GetAsyncKeyState via is_key_pressed() to poll modifier state (hook-free).

        Args:
            max_wait: Maximum time to wait in seconds (default: 2.0)

        Returns:
            True if no modifiers pressed, False if timeout
        """
        start_time = time.time()

        while time.time() - start_time < max_wait:
            modifiers_pressed = False

            for key in ['ctrl', 'alt', 'shift', 'win']:
                if is_key_pressed(key):
                    modifiers_pressed = True
                    logger.debug(f"Modifier {key} still pressed, waiting...")
                    break

            if not modifiers_pressed:
                return True

            time.sleep(0.05)

        logger.warning("Timeout waiting for modifier keys to be released")
        return False

    def _paste_via_hotkey(self):
        """
        Send Ctrl+V to paste clipboard content into the currently active application.

        Key insight: We DON'T need to switch apps!
        - User works in their editor/app
        - User presses the paste hotkey
        - Hotkey is detected even if terminal is in background
        - Script transcribes in background
        - User's app REMAINS the active app the whole time
        - We just send Ctrl+V to the active app

        Returns:
            True if successful, False otherwise -- including when a modifier key
            is down right before the keystroke and stays down past the wait: then
            nothing is sent (#345).
        """
        try:
            # 50 ms more for the clipboard. It was the settle time after synthetic
            # key-ups the tool no longer sends; what it still does is keep the
            # paste clear of a program that reads the clipboard about 100 ms after
            # the copy (seen in about 0.7 % of inserts, #345).
            time.sleep(0.05)

            # Checked again right before the keystroke (#345): a modifier pressed
            # since the check before the copy -- the next hotkey, AltGr -- would
            # turn this paste into another shortcut, such as Ctrl+Alt+V.
            if not self._ensure_no_modifiers_pressed():
                return False

            # Send Ctrl+V to the currently active application
            logger.debug("About to send Ctrl+V to active application")

            with self.keyboard_lock:
                keyboard.send('ctrl+v')
                logger.debug("Ctrl+V sent")

            return True

        except Exception as e:
            logger.error(f"Error sending Ctrl+V: {e}", exc_info=True)
            return False

    def _insert_text_via_clipboard(self, text: str) -> "_InsertOutcome":
        """
        Insert text via clipboard with original content restoration

        Args:
            text: Text to insert

        Returns:
            _InsertOutcome: success flags plus, when the paste failed and we fell
            back to typing (which is length-capped, #7), what was typed. success is
            also False when a trusted text control proves the text did not arrive
            (#255); a target that cannot prove it either way counts as inserted.
        """
        try:
            # Wait until user has released all modifier keys
            if not self._ensure_no_modifiers_pressed():
                logger.error("Cannot insert via clipboard - modifiers still pressed after timeout")
                return _InsertOutcome(success=False)

            _clipboard_diag("pre-read")

            # Save current clipboard content
            original_clipboard = None
            clipboard_had_non_text = False
            try:
                original_clipboard = pyperclip.paste()
                if original_clipboard is None or original_clipboard == "":
                    clipboard_had_non_text = True
                    logger.debug("Empty clipboard detected - might be non-text content")
                else:
                    logger.debug(f"Clipboard content saved ({len(original_clipboard)} chars)")
            except Exception as e:
                logger.warning(f"Could not read clipboard (might contain image): {e}")
                clipboard_had_non_text = True

            # Copy text to clipboard
            pyperclip.copy(text)
            logger.debug(f"Text copied to clipboard ({len(text)} chars): '{text[:50]}{'...' if len(text) > 50 else ''}'")
            _clipboard_diag("post-copy")

            # Stale-paste-gate workaround (#29): after non-text content the
            # target may still cache "paste disabled" and swallow our Ctrl+V.
            # Nudge it before the wait below, so its UpdateUI runs during it.
            focus_hwnd = _diag_focus_window()
            focus_class = _window_class(focus_hwnd)
            if clipboard_had_non_text and focus_class == "Scintilla":
                _nudge_scintilla_updateui(focus_hwnd)

            # Delay to ensure clipboard is updated - longer if non-text was in clipboard
            if clipboard_had_non_text:
                logger.debug("Non-text clipboard detected, using longer delay for compatibility")
                _diag_sample_window("pre-paste-wait", 0.2)  # 200ms for apps like Notepad++ to recognize change
            else:
                _diag_sample_window("pre-paste-wait", 0.1)

            # Another program can write to the clipboard during the wait above, so a
            # mismatch gets one fresh copy (#255). Still different: paste as it is, or
            # a program that rewrites every copy would block all inserts. The copy
            # stays inside this try -- its error must not end in the typed fallback.
            try:
                clipboard_check = pyperclip.paste()
                if clipboard_check != text:
                    logger.warning(f"Clipboard mismatch! Expected {len(text)} chars, got "
                                   f"{len(clipboard_check)} chars; copying once more")
                    pyperclip.copy(text)
                    _diag_sample_window("pre-paste-wait", 0.1)
                    clipboard_check = pyperclip.paste()
                if clipboard_check == text:
                    logger.debug(f"Clipboard verified: content matches ({len(clipboard_check)} chars)")
                else:
                    logger.warning(f"Clipboard still holds other content "
                                   f"({len(clipboard_check)} chars); pasting it as it is")
            except Exception as e:
                logger.warning(f"Could not verify clipboard: {e}")

            _clipboard_diag("pre-paste")

            # Ground truth for #29: text length of the focused control before
            # and after the paste tells whether it actually landed.
            len_before = _diag_text_length(focus_hwnd)
            logger.debug(
                f"[CLIPDIAG focus] {_describe_hwnd(focus_hwnd)} "
                f"text_length_before={len_before}"
            )

            # Send Ctrl+V to the ACTIVE application
            paste_success = self._paste_via_hotkey()

            if not paste_success:
                logger.warning("Paste via hotkey failed")
                return _InsertOutcome(success=False)

            # Delay after insertion
            _diag_sample_window("post-paste", CLIPBOARD_RESTORE_DELAY)
            _clipboard_diag("post-paste")

            # Verified single retry (#29; widened in #225): fires on any
            # provably-unlanded paste — a control whose WM_GETTEXTLENGTH answer
            # is trustworthy, a length that provably did not change, and the
            # focus still on the same control — whatever the clipboard held
            # before. It was first gated to the non-text path only, on the
            # assumption the text path never failed; a WSLg clipboard-
            # contention miss disproved that (2026-08-20: msrdc.exe/WSLg
            # briefly held the clipboard on a text-path insert, Scintilla's
            # paste silently no-opped, zero length delta). The double-paste
            # safety below never depended on that gate. Residual double-paste
            # risk is confined to two narrow cases: a paste that replaced a
            # selection of exactly equal length, and a target in a nested
            # message loop that answers sent messages while the V keydown still
            # waits in its input queue. Must run BEFORE the restore below,
            # while the clipboard still holds the transcript.
            len_after = _diag_text_length(focus_hwnd)
            if (
                focus_class in _TEXT_CONTROL_CLASSES
                and len_before is not None
                and len_after == len_before
            ):
                # Re-measure once before retrying: a busy target may process
                # the paste a moment after our first measurement.
                time.sleep(_PASTE_REMEASURE_DELAY)
                len_after = _diag_text_length(focus_hwnd)
                if len_after == len_before and _diag_focus_window() == focus_hwnd:
                    logger.warning(
                        f"Paste did not land in {focus_class} target "
                        f"(text length unchanged at {len_before}); "
                        f"nudging and retrying once"
                    )
                    if focus_class == "Scintilla":
                        _nudge_scintilla_updateui(focus_hwnd)
                        time.sleep(0.1)
                    # After a retry that could not be sent, nothing is measured
                    # again: the unchanged length read above stands, and the
                    # verdict below fails the insert.
                    paste_success = self._paste_via_hotkey()
                    if paste_success:
                        time.sleep(CLIPBOARD_RESTORE_DELAY)
                        len_after = _diag_text_length(focus_hwnd)
                        if len_after == len_before:
                            # The retry gets the patience the first paste got,
                            # still before the restore: the verdict reads this.
                            time.sleep(_PASTE_REMEASURE_DELAY)
                            len_after = _diag_text_length(focus_hwnd)

            # Restore prior clipboard only when real text was saved; an empty
            # string means non-text/empty content, and copy("") would wipe the
            # transcript ~100 ms after Ctrl+V before it lands (#23).
            if original_clipboard:
                try:
                    pyperclip.copy(original_clipboard)
                    logger.debug("Original clipboard content restored")
                except Exception as e:
                    logger.warning(f"Could not restore clipboard: {e}")

            landed = True   # unless a trusted control proves otherwise
            # The verdict reads the length taken before the restore: the one
            # the retry decision rested on, or after a retry its own (#345).
            if len_before is None or len_after is None:
                logger.debug(
                    f"[CLIPDIAG verdict] text length unavailable "
                    f"(before={len_before}, after={len_after})"
                )
            elif focus_class not in _TEXT_CONTROL_CLASSES:
                # WM_GETTEXTLENGTH outside the trusted classes falls through
                # to DefWindowProc, which answers with the window-title
                # length — so the delta is meaningless as paste evidence
                # here, regardless of its sign. Record the raw numbers for
                # forensics but don't pretend we know whether it landed
                # (#33).
                delta = len_after - len_before
                logger.debug(
                    f"[CLIPDIAG verdict] text_length {len_before} -> {len_after} "
                    f"(delta {delta:+d}, pasted text was {len(text)} chars): "
                    f"INCONCLUSIVE (untrusted length source)"
                )
            else:
                delta = len_after - len_before
                # A negative delta means the paste replaced a longer
                # selection — that is a landed paste, not a failure.
                landed = delta != 0
                verdict = "PASTE LANDED" if landed else "PASTE DID NOT LAND"
                # Untrusted classes were routed to the elif above; this
                # branch is trusted-only, so a zero delta is a genuine miss.
                log = logger.debug if landed else logger.warning
                log(
                    f"[CLIPDIAG verdict] text_length {len_before} -> {len_after} "
                    f"(delta {delta:+d}, pasted text was {len(text)} chars): {verdict}"
                )

            return _InsertOutcome(success=landed)

        except Exception as e:
            logger.error(f"Error during clipboard insertion: {e}")
            # Fallback to keyboard.write -- capped like the primary typed path (#7)
            try:
                logger.info("Trying fallback to keyboard.write()", extra=FILE_ONLY)
                to_type, truncated, original_len = cap_typed_text(text)
                with self.keyboard_lock:
                    keyboard.write(to_type)
                if truncated:
                    logger.info(
                        f"Typed fallback capped: {original_len} -> {len(to_type)} chars "
                        f"(cap {TYPED_INSERT_CAP}); full transcript kept in history (#7)",
                        extra=FILE_ONLY)
                return _InsertOutcome(success=True, typed_fallback=True,
                                      truncated=truncated, typed_chars=len(to_type),
                                      original_chars=original_len)
            except Exception as e2:
                logger.error(f"Fallback also failed: {e2}")
                return _InsertOutcome(success=False)

    def _output_manager_thread(self):
        """Thread that handles sequential text output"""
        logger.info("Output manager thread started", extra=FILE_ONLY)

        while self.running:
            try:
                with self.output_condition:
                    # Idle until a task is popped below; _inserting reflects "a task
                    # is being handled" and is reset here on every fresh wait so it is
                    # False whenever the thread is parked (#196).
                    self._inserting = False
                    # Wait until something needs to be done
                    while self.running:
                        # Check if next sequence is ready (positive sequence numbers)
                        if self.next_sequence_to_output in self.output_queue:
                            task = self.output_queue[self.next_sequence_to_output]
                            if task.is_complete:
                                # This sequence is ready!
                                del self.output_queue[self.next_sequence_to_output]
                                self._inserting = True   # popped -> handling in flight
                                break

                        # Check for immediate tasks (negative sequence numbers)
                        immediate_tasks = [t for t in self.output_queue.values()
                                         if t.sequence_number < 0 and t.is_complete]
                        if immediate_tasks:
                            # Immediate tasks can always be output immediately
                            # Sort by sequence number (most recent first for negative numbers)
                            immediate_tasks.sort(key=lambda t: t.sequence_number, reverse=True)
                            task = immediate_tasks[0]
                            del self.output_queue[task.sequence_number]
                            self._inserting = True       # popped -> handling in flight
                            break

                        # Nothing to do - wait with timeout
                        self.output_condition.wait(timeout=OUTPUT_QUEUE_TIMEOUT)

                        # Check if we should exit after timeout
                        if not self.running:
                            return
                    else:
                        # running is False
                        return

                    # Process task
                    if task.sequence_number < 0:  # Immediate task with negative sequence
                        logger.debug(f"Output manager: Processing immediate task (Seq: {task.sequence_number})")
                    else:
                        logger.debug(f"Output manager: Processing sequence {task.sequence_number}")
                        self.next_sequence_to_output += 1

                # Wait for key release if needed (for immediate inserts)
                if task.wait_for_key_release and task.trigger_keys:
                    logger.debug(f"Task {task.sequence_number} waiting for key release: {task.trigger_keys}")
                    max_wait = 2.0
                    start_time = time.time()

                    while time.time() - start_time < max_wait:
                        keys_pressed = False
                        for key in task.trigger_keys:
                            if is_key_pressed(key):
                                keys_pressed = True
                                break

                        if not keys_pressed:
                            logger.debug(f"All keys released for task {task.sequence_number}")
                            break

                        time.sleep(0.01)
                    else:
                        logger.warning(f"Timeout waiting for key release for task {task.sequence_number}")

                # Output text (outside of lock!)
                if task.transcript and not task.is_error:
                    # Check if auto-insert is disabled (text only saved for later)
                    if not task.auto_insert:
                        logger.debug(f"Text for sequence {task.sequence_number} processed but NOT inserted (auto_insert=False)")
                        # Surface the READY state on the console (#37)
                        if self.on_task_complete:
                            self.on_task_complete(event='ready',
                                                  seq=task.sequence_number,
                                                  chars=len(task.transcript))
                        # Continue to next task (don't insert)
                        continue

                    try:
                        if task.use_clipboard:
                            # Clipboard insertion
                            outcome = self._insert_text_via_clipboard(task.transcript)
                            if outcome.success:
                                # Log insertion
                                if task.sequence_number < 0:
                                    logger.debug(f"Immediate text inserted via clipboard (Seq: {task.sequence_number}, {len(task.transcript)} chars)")
                                else:
                                    logger.debug(f"Text for sequence {task.sequence_number} inserted via clipboard")

                                # Press Enter if send_after_insert is enabled.
                                # On the rare paste-failed typed fallback this also
                                # sends a capped text (notice included) -- accepted:
                                # send is chosen for chat targets, not paste-hostile
                                # ones, so the fallback almost never fires here (#7).
                                if task.send_after_insert:
                                    logger.debug(f"Pressing Enter to send message (Seq: {task.sequence_number})")
                                    time.sleep(0.2)  # Short pause for safety
                                    pyautogui.press('return')
                                    logger.debug(f"Text sent via Enter key (Seq: {task.sequence_number})")

                                # Call completion callback if registered
                                if self.on_task_complete:
                                    if outcome.typed_fallback:
                                        # Clipboard failed and we typed instead -> report
                                        # it as a typed insert so the cap surfaces (#7).
                                        self.on_task_complete(event='inserted',
                                                              seq=task.sequence_number,
                                                              chars=outcome.typed_chars,
                                                              sent=task.send_after_insert,
                                                              mode='typing',
                                                              truncated=outcome.truncated,
                                                              cap=TYPED_INSERT_CAP,
                                                              original_chars=outcome.original_chars)
                                    else:
                                        self.on_task_complete(event='inserted',
                                                              seq=task.sequence_number,
                                                              chars=len(task.transcript),
                                                              sent=task.send_after_insert)
                            else:
                                logger.error("Clipboard insertion failed")
                                if self.on_task_complete:
                                    self.on_task_complete(event='failed',
                                                          kind='insertion',
                                                          seq=task.sequence_number)
                        else:
                            # Keyboard typing using keyboard.write()
                            logger.debug("Typing text into active application using keyboard.write()")

                            # Wait until user has released all modifier keys
                            if not self._ensure_no_modifiers_pressed():
                                logger.error(f"Cannot insert sequence {task.sequence_number} - modifiers still pressed after timeout")
                                # Same root cause surfaces as a failed insert on
                                # the clipboard path (False return above), so
                                # report it here too (#37)
                                if self.on_task_complete:
                                    self.on_task_complete(event='failed',
                                                          kind='insertion',
                                                          seq=task.sequence_number)
                                continue

                            # Cap the typed text below the SendInput overflow point
                            # (#7). Computed before the lock (pure/cheap), so the
                            # keyboard_lock still wraps only the write.
                            to_type, truncated, original_len = cap_typed_text(task.transcript)
                            with self.keyboard_lock:
                                keyboard.write(to_type)
                            if truncated:
                                logger.info(
                                    f"Typed insert capped: {original_len} -> {len(to_type)} chars "
                                    f"(cap {TYPED_INSERT_CAP}); full transcript kept in history (#7)",
                                    extra=FILE_ONLY)

                            # Log insertion
                            if task.sequence_number < 0:
                                logger.debug(f"Immediate text inserted (Seq: {task.sequence_number}, {len(to_type)} chars)")
                            else:
                                logger.debug(f"Text for sequence {task.sequence_number} inserted")

                            # Press Enter if send_after_insert is enabled. A capped
                            # typed insert still presses Enter (sends body + notice) --
                            # a benign accepted edge, not special-cased (#7).
                            if task.send_after_insert:
                                logger.debug(f"Pressing Enter to send message (Seq: {task.sequence_number})")
                                time.sleep(0.2)  # Short pause for safety
                                pyautogui.press('return')
                                logger.debug(f"Text sent via Enter key (Seq: {task.sequence_number})")

                            # Call completion callback if registered
                            if self.on_task_complete:
                                self.on_task_complete(event='inserted',
                                                      seq=task.sequence_number,
                                                      chars=len(to_type),
                                                      sent=task.send_after_insert,
                                                      mode='typing',
                                                      truncated=truncated,
                                                      cap=TYPED_INSERT_CAP,
                                                      original_chars=original_len)

                    except Exception as e:
                        logger.error(f"Error during insertion: {e}")
                        if self.on_task_complete:
                            self.on_task_complete(event='failed',
                                                  kind='insertion',
                                                  seq=task.sequence_number)
                elif task.no_speech:
                    # #133: every engine ran clean and returned empty -- the
                    # recording held no speech. A benign verdict, not a failure:
                    # route the honest 'no speech' panel, never the FAILED path.
                    logger.info(f"No speech in sequence {task.sequence_number}", extra=FILE_ONLY)
                    if self.on_task_complete:
                        self.on_task_complete(event='no_speech',
                                              seq=task.sequence_number)
                elif task.is_error:
                    logger.info(f"Skipping errored sequence {task.sequence_number}", extra=FILE_ONLY)
                    if self.on_task_complete:
                        self.on_task_complete(event='failed',
                                              kind='transcription',
                                              seq=task.sequence_number,
                                              reason=task.error_reason,
                                              provider=task.error_provider,
                                              inconclusive=task.error_inconclusive)

            except Exception as e:
                logger.error(f"Error in output manager: {e}", exc_info=True)

        logger.info("Output manager thread stopped", extra=FILE_ONLY)

    def stop(self):
        """Stop the output manager"""
        logger.info("Stopping output manager...", extra=FILE_ONLY)
        self.running = False
        with self.output_condition:
            self.output_condition.notify()

        # Wait for thread to finish
        self.output_thread.join(timeout=2)
        logger.info("Output manager stopped", extra=FILE_ONLY)
