#!/usr/bin/env python3
"""The clipboard insert, driven end to end against fakes: copy, Ctrl+V, retry, restore.

    python3 test_clipboard_insert.py    # verify, exit non-zero on failure

`_insert_text_via_clipboard` is the route nearly every dictation takes, and its success
path had no test: `test_typed_cap_wiring.py` enters it only to make `pyperclip.copy`
raise and reach the typed fallback, and nothing reached `_paste_via_hotkey` at all.
This driver runs both real methods and records, in order, what they do to the
clipboard, the keyboard and the target control.

What it pins:

  - The order: the transcript is copied, Ctrl+V is sent, and only then does the
    user's previous clipboard come back -- so the target receives the transcript.
  - One Ctrl+V for a paste that lands, also in a text control that processes it only
    after the first length read: such a control is given time, not a second paste.
  - A second Ctrl+V when a text control's length provably did not change, sent while
    the clipboard still holds the transcript (#29, #225) -- and no third when that one
    misses too, which the verdict reports as DID NOT LAND and the outcome as failed.
  - The send variant, through the real output thread (#255): no Enter and a failed
    insert when the text provably did not arrive, also when a dialog has taken the
    focus since; Enter when it landed or nobody can tell. One Enter, 0.2 s after
    everything else -- the same for a text that is typed, on the typed route or
    because the copy failed, and none when the typing fails (#257).
  - Another program's text on the clipboard before the Ctrl+V: the transcript is copied
    once more. If that does not help either, the paste goes out all the same (#255).
  - Nothing after the restore -- no window, no wait, no re-read -- while a retry is
    measured before it, with the first paste's re-measure when it lands slowly (#345).
  - A modifier held past the wait leaves the clipboard and the keyboard untouched.
  - The same check again right before Ctrl+V: a modifier pressed after the copy and
    still down sends nothing and leaves the transcript on the clipboard (#345).
  - The log never quotes the dictation or anything the clipboard held, checked after
    every insert on every route; it names a window's class and program, never its
    title (D-036).

The cases assert on the copies and sends, on what the target ends up holding, on the
outcome and on the verdict line; waits only where the timing is the point. For those,
every collaborator call lands in one ordered event list (`InsertRig.events`: sleeps,
sampling windows, modifier polls and length reads included).

How the fakes work: `output_handler`'s `time` is a virtual clock whose `sleep` only
advances it, so no case sleeps, and the #29 sampling windows are recorded by label
instead of run. The target is a text control whose length grows by what the clipboard
held at the moment a Ctrl+V lands -- read at landing, as a real control reads it when
it processes the keystroke, so a clipboard restored too early shows up as the wrong
text in the target. A case says per Ctrl+V when it lands, or that it never does.

The Win32 diagnostics left in place (`_clipboard_diag`, `_describe_hwnd`) run against
the null DLL of `test_typed_cap_wiring.py`, where every call answers 0. Only the case
about window titles gives them windows that answer.
"""
import contextlib
import ctypes
import logging
import sys
import threading
import types
from unittest import mock


# ---- import the Windows-only module off Windows (as in test_typed_cap_wiring.py) ----
class _AnyCallable:
    def __call__(self, *a, **k):
        return 0

    def __getattr__(self, n):
        return _AnyCallable()

    def __setattr__(self, n, v):  # swallow the module-level argtypes/restype config
        pass


class _FakeDLLNamespace:
    def __getattr__(self, n):
        return _AnyCallable()


ctypes.windll = _FakeDLLNamespace()
ctypes.WinDLL = lambda *a, **k: _AnyCallable()

# setdefault, never assignment -- see test_typed_cap_wiring.py for why.
for _mod in ("keyboard", "pyperclip"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))

logging.getLogger("Thoughtborne").setLevel(logging.CRITICAL)

import output_handler as oh  # noqa: E402

TRANSCRIPT = "A short dictation that should arrive through Ctrl+V."
PREVIOUS = "what the user had copied"
EXISTING = 40                             # characters the control holds beforehand
FOCUS = 0x1234
TEXT_CONTROL = "Edit"                     # trusted: its length is the document's
BROWSER = "Chrome_RenderWidgetHostHWND"   # untrusted: its length is the window title's
PASTE = ("send", "ctrl+v")
ENTER = ("send", "enter")


# ---- harness ---------------------------------------------------------------
class _Capture(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.messages = []

    def emit(self, record):
        self.messages.append(record.getMessage())


class InsertRig:
    """One clipboard insert against fakes, recorded in `events`.

    `lands` gives, per Ctrl+V in order, the seconds until the target processes it,
    or None for one it never processes; a Ctrl+V past the end of the list lands at
    once. `key_down(key)` answers the modifier poll and `focus()` names the focused
    control; a case may replace either. `foreign` is what another program writes to
    the clipboard, one text per wait before Ctrl+V; `refused` names the copies that
    raise, as pyperclip does while another program holds the clipboard open (2 = the
    second one).
    """

    def __init__(self, target_class, lands=()):
        self.target_class = target_class
        self.lands = list(lands)
        self.key_down = lambda key: False
        self.focus = lambda: FOCUS
        self.foreign, self.refused = [], ()
        self.copies = 0
        self.now = 0.0
        self.events = []
        self.clipboard = [(self.now, PREVIOUS)]   # (time, content), oldest first
        self.landings = []                        # when each processed Ctrl+V landed
        self.log = []
        self.outcome = None

    # -- the collaborators, swapped in as module globals of output_handler --
    def _sleep(self, seconds):
        self.events.append(("sleep", seconds))
        self.now += seconds

    def _window(self, label, seconds):
        self.events.append(("window", label, seconds))
        self.now += seconds
        if label == "pre-paste-wait" and self.foreign:
            self.clipboard.append((self.now, self.foreign.pop(0)))

    def _copy(self, text):
        self.copies += 1
        if self.copies in self.refused:
            raise RuntimeError("Error calling OpenClipboard (simulated)")
        self.events.append(("copy", text))
        self.clipboard.append((self.now, text))

    def _send(self, combo):
        self.events.append(("send", combo))
        if combo == "ctrl+v":
            delay = self.lands.pop(0) if self.lands else 0.0
            if delay is not None:
                self.landings.append(self.now + delay)

    def _write(self, text):
        self.events.append(("write", text))

    def _key(self, key):
        self.events.append(("key", key))
        return self.key_down(key)

    def _length(self, hwnd):
        length = EXISTING + len(self.received())
        self.events.append(("measure", length))
        return length

    # -- what the cases read --
    def received(self):
        """What the target holds by now: per landed Ctrl+V, the clipboard as it stood
        at that moment."""
        return "".join([content for t, content in self.clipboard if t <= at][-1]
                       for at in self.landings if at <= self.now)

    def actions(self):
        """The copies, sends and typed writes: the sequence itself, without the
        waits and reads around it."""
        return [e for e in self.events if e[0] in ("copy", "send", "write")]

    def verdict(self):
        lines = [m for m in self.log if m.startswith("[CLIPDIAG verdict]")]
        return lines[-1] if lines else ""

    def run(self, text=TRANSCRIPT):
        """The insert method alone, on this thread."""
        manager = oh.OutputManager()
        manager.stop()   # the queue thread is not needed
        with self._fakes():
            self.outcome = manager._insert_text_via_clipboard(text)
        return self

    def run_send_variant(self, use_clipboard=True):
        """The insert as a send task through the real output thread, typed instead
        with `use_clipboard=False`; returns what that thread reported."""
        reports, reported = [], threading.Event()

        def on_complete(**kw):
            reports.append(kw)
            reported.set()

        with self._fakes():
            manager = oh.OutputManager(on_task_complete_callback=on_complete)
            try:
                manager.add_task(oh.TranscriptionTask(
                    sequence_number=manager.get_next_sequence_number(),
                    timestamp="20261230_000000", transcript=TRANSCRIPT, is_complete=True,
                    use_clipboard=use_clipboard, send_after_insert=True))
                reported.wait(5.0)
            finally:
                manager.stop()
        assert len(reports) == 1, f"expected one report, got {reports}"
        return reports[0]

    @contextlib.contextmanager
    def _fakes(self):
        fakes = {
            "time": types.SimpleNamespace(sleep=self._sleep, time=lambda: self.now),
            "pyperclip": types.SimpleNamespace(copy=self._copy,
                                               paste=lambda: self.clipboard[-1][1]),
            "keyboard": types.SimpleNamespace(send=self._send, write=self._write),
            "is_key_pressed": self._key,
            "_diag_focus_window": lambda: self.focus(),
            "_window_class": lambda hwnd: self.target_class,
            "_diag_text_length": self._length,
            "_diag_sample_window": self._window,
        }
        saved = {name: getattr(oh, name) for name in fakes}
        capture, level = _Capture(), oh.logger.level
        oh.logger.addHandler(capture)
        oh.logger.setLevel(logging.DEBUG)
        for name, fake in fakes.items():
            setattr(oh, name, fake)
        try:
            yield
        finally:
            for name, value in saved.items():
                setattr(oh, name, value)
            oh.logger.removeHandler(capture)
            oh.logger.setLevel(level)
            self.log = capture.messages
        # Whatever the case is about: no content in the log (D-036).
        log = "\n".join(self.log)
        for text in {TRANSCRIPT, *(content for _, content in self.clipboard)}:
            assert text[:10] not in log, f"the log quotes {text!r}"


def assert_inserted(rig, sends, landed=True):
    """Copied, pasted `sends` times, then the user's clipboard put back -- and
    reported as an insert, or as a failed one if it did not land; never as the
    typed fallback."""
    expected = [("copy", TRANSCRIPT)] + [("send", "ctrl+v")] * sends + [("copy", PREVIOUS)]
    assert rig.actions() == expected, f"expected {expected}, got {rig.actions()}"
    assert rig.outcome.success is landed and not rig.outcome.typed_fallback, rig.outcome


# ======================================================================
# The order
# ======================================================================

def test_the_transcript_is_pasted_before_the_clipboard_is_restored():
    rig = InsertRig(BROWSER).run()
    assert_inserted(rig, sends=1)
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert "INCONCLUSIVE" in rig.verdict(), rig.verdict()


def test_the_log_names_class_and_program_but_no_window_title():
    """The title is there to be read, and no line of the whole insert has it."""
    def answers(text, at):
        def fill(*args):
            args[at].value = text
            return 1
        return fill

    windows = _AnyCallable()
    vars(windows).update(
        GetForegroundWindow=lambda: FOCUS, GetClipboardOwner=lambda: FOCUS,
        GetOpenClipboardWindow=lambda: FOCUS, GetClassNameW=answers("Notepad", 1),
        GetWindowTextW=answers("Letter to Ann", 1))
    system = _AnyCallable()
    vars(system).update(OpenProcess=lambda *a: 1,
                        QueryFullProcessImageNameW=answers("C:\\Apps\\notepad.exe", 2))
    with mock.patch.multiple(oh, _diag_user32=windows, _diag_kernel32=system):
        rig = InsertRig(BROWSER).run()
    assert_inserted(rig, sends=1)
    log = "\n".join(rig.log)
    assert "foreground=[Notepad|notepad.exe]" in log, log
    assert "Letter" not in log, log


def test_a_paste_that_lands_is_sent_once():
    rig = InsertRig(TEXT_CONTROL).run()
    assert_inserted(rig, sends=1)
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert rig.verdict().endswith(": PASTE LANDED"), rig.verdict()


def test_a_slow_text_control_gets_time_not_a_second_paste():
    # Lands after the first length read and before the re-read that follows it: a
    # retry here would paste the transcript twice.
    rig = InsertRig(TEXT_CONTROL, lands=[0.2]).run()
    assert_inserted(rig, sends=1)
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert rig.verdict().endswith(": PASTE LANDED"), rig.verdict()


# ======================================================================
# The retry
# ======================================================================

def test_a_paste_that_did_not_land_is_sent_again_before_the_restore():
    rig = InsertRig(TEXT_CONTROL, lands=[None]).run()
    assert_inserted(rig, sends=2)
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert rig.verdict().endswith(": PASTE LANDED"), rig.verdict()


def test_a_retry_that_misses_too_is_reported_and_not_repeated():
    rig = InsertRig(TEXT_CONTROL, lands=[None, None]).run()
    assert_inserted(rig, sends=2, landed=False)
    assert rig.received() == "", f"the target received {rig.received()!r}"
    assert rig.verdict().endswith(": PASTE DID NOT LAND"), rig.verdict()


def test_nothing_waits_after_the_restore_and_a_retry_is_measured_before_it():
    # #345: the restore ends the insert -- no window, no wait, no re-read after it.
    for rig in (InsertRig(BROWSER).run(), InsertRig(TEXT_CONTROL).run(),
                InsertRig(TEXT_CONTROL, lands=[None]).run()):
        tail = rig.events[rig.events.index(("copy", PREVIOUS)) + 1:]
        assert tail == [], f"after the restore: {tail}"

    def after_last_send(rig):
        last = max(i for i, e in enumerate(rig.events) if e == ("send", "ctrl+v"))
        return rig.events[last + 1:]

    landed = EXISTING + len(TRANSCRIPT)
    # A retry that lands at once is measured once ...
    rig = InsertRig(TEXT_CONTROL, lands=[None]).run()
    expected = [("sleep", oh.CLIPBOARD_RESTORE_DELAY), ("measure", landed),
                ("copy", PREVIOUS)]
    assert after_last_send(rig) == expected, after_last_send(rig)
    # ... a slow one gets the first paste's patience, still before the restore.
    rig = InsertRig(TEXT_CONTROL, lands=[None, 0.2]).run()
    expected = [("sleep", oh.CLIPBOARD_RESTORE_DELAY), ("measure", EXISTING),
                ("sleep", oh._PASTE_REMEASURE_DELAY), ("measure", landed),
                ("copy", PREVIOUS)]
    assert after_last_send(rig) == expected, after_last_send(rig)
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert rig.verdict().endswith(": PASTE LANDED"), rig.verdict()


# ======================================================================
# Held modifiers
# ======================================================================

def test_a_held_modifier_leaves_clipboard_and_keyboard_alone():
    rig = InsertRig(TEXT_CONTROL)
    rig.key_down = lambda key: key == "alt"
    rig.run()
    assert rig.actions() == [], f"acted with Alt held: {rig.actions()}"
    assert rig.outcome.success is False, rig.outcome
    assert rig.clipboard[-1][1] == PREVIOUS, "the user's clipboard was replaced"


def test_the_modifiers_are_checked_again_right_before_ctrl_v():
    # #345: a modifier pressed after the check before the copy -- the next hotkey,
    # AltGr -- would otherwise go out with the Ctrl+V.
    rig = InsertRig(TEXT_CONTROL).run()
    send = rig.events.index(("send", "ctrl+v"))
    poll = [("key", k) for k in ("ctrl", "alt", "shift", "win")]
    assert rig.events[send - 5:send] == [("sleep", 0.05)] + poll, rig.events[:send]

    # Pressed after the copy and held: nothing is sent, nothing put back -- the
    # transcript stays on the clipboard for a manual paste.
    rig = InsertRig(TEXT_CONTROL)
    rig.key_down = lambda key: key == "alt" and ("copy", TRANSCRIPT) in rig.events
    rig.run()
    assert rig.actions() == [("copy", TRANSCRIPT)], rig.actions()
    assert rig.outcome.success is False, rig.outcome
    assert rig.clipboard[-1][1] == TRANSCRIPT, rig.clipboard

    # Released within the wait: the paste goes out after the release.
    released = 1.0
    rig = InsertRig(TEXT_CONTROL)
    rig.key_down = lambda key: (key == "alt" and ("copy", TRANSCRIPT) in rig.events
                                and rig.now < released)
    rig.run()
    assert_inserted(rig, sends=1)
    assert rig.landings[0] >= released, f"Ctrl+V sent at {rig.landings[0]} s, Alt still down"

    # Held during a retry: no second Ctrl+V, and the insert counts as failed --
    # the text is not there.
    rig = InsertRig(TEXT_CONTROL, lands=[None])
    rig.key_down = lambda key: key == "alt" and ("send", "ctrl+v") in rig.events
    rig.run()
    assert_inserted(rig, sends=1, landed=False)
    assert rig.verdict().endswith(": PASTE DID NOT LAND"), rig.verdict()


# ======================================================================
# The send variant (#255)
# ======================================================================

def assert_sent(rig, report):
    """Reported as inserted and sent, with one Enter: the last thing done, after a
    pause that gives the target time to take the text in."""
    assert (report["event"], report.get("sent")) == ("inserted", True), report
    assert rig.actions().count(ENTER) == 1, rig.actions()
    assert rig.events[-2:] == [("sleep", 0.2), ENTER], rig.events[-3:]


def test_enter_follows_a_paste_that_landed_or_that_nobody_can_judge():
    def answering(after_the_paste):
        rig = InsertRig(TEXT_CONTROL)
        measure = rig._length
        rig._length = lambda hwnd: (after_the_paste(measure(hwnd)) if PASTE in rig.events
                                    else measure(hwnd))
        return rig

    for what, rig, pastes in (
            ("landed", InsertRig(TEXT_CONTROL), 1),
            ("landed over a longer selection", answering(lambda length: length - 60), 1),
            ("landed on the retry", InsertRig(TEXT_CONTROL, lands=[None]), 2),
            ("no usable answer", InsertRig(BROWSER, lands=[None]), 1),
            ("no answer after the paste", answering(lambda length: None), 1)):
        report = rig.run_send_variant()
        assert report["event"] == "inserted", f"{what}: {report}"
        assert_sent(rig, report)
        assert rig.actions().count(PASTE) == pastes, f"{what}: {rig.actions()}"


def test_no_enter_and_a_failed_insert_when_the_text_provably_did_not_arrive():
    rig = InsertRig(TEXT_CONTROL, lands=[None, None])
    report = rig.run_send_variant()
    assert (report["event"], report.get("kind")) == ("failed", "insertion"), report
    # The paste, its one retry, the user's clipboard back -- and no Enter.
    assert rig.actions() == [("copy", TRANSCRIPT), PASTE, PASTE, ("copy", PREVIOUS)], (
        rig.actions())


def test_a_dialog_that_took_the_focus_gets_neither_a_retry_nor_enter():
    # Seen on 2026-09-06: the paste opened a dialog instead of landing, and Enter
    # went into it. A lost focus rules out the retry, not the verdict.
    rig = InsertRig(TEXT_CONTROL, lands=[None])
    rig.focus = lambda: FOCUS + 1 if PASTE in rig.events else FOCUS
    report = rig.run_send_variant()
    assert (report["event"], report.get("kind")) == ("failed", "insertion"), report
    assert rig.actions() == [("copy", TRANSCRIPT), PASTE, ("copy", PREVIOUS)], (
        rig.actions())


def test_another_programs_copy_is_replaced_before_the_paste():
    # Written during the wait after the copy: the transcript goes back, and gets the
    # same wait again before the Ctrl+V.
    rig = InsertRig(BROWSER)
    rig.foreign = ["foreign"]
    assert_sent(rig, rig.run_send_variant())
    assert rig.received() == TRANSCRIPT, f"the target received {rig.received()!r}"
    assert rig.actions() == [("copy", TRANSCRIPT), ("copy", TRANSCRIPT), PASTE,
                             ("copy", PREVIOUS), ENTER], rig.actions()
    waits = [e for e in rig.events if e[:2] == ("window", "pre-paste-wait")]
    assert len(waits) == 2 and waits[0] == waits[1], waits


def test_a_clipboard_that_stays_foreign_does_not_block_the_insert():
    # Rewritten again, or held open so that the second copy raises: the paste goes out
    # as it is, never through the typed fallback.
    for foreign, refused in ((["rewritten", "rewritten"], ()), (["rewritten"], (2,))):
        rig = InsertRig(BROWSER)
        rig.foreign, rig.refused = foreign, refused
        report = rig.run_send_variant()
        assert_sent(rig, report)
        assert "mode" not in report, f"reported as typed: {report}"
        assert rig.received() == "rewritten", f"the target received {rig.received()!r}"
        assert rig.actions()[-3:] == [PASTE, ("copy", PREVIOUS), ENTER], rig.actions()
        assert not any(e[0] == "write" for e in rig.events), rig.actions()


def test_enter_follows_a_typed_text_too():
    # The typed route, and the clipboard route typing because the copy failed.
    for use_clipboard, refused in ((False, ()), (True, (1,))):
        rig = InsertRig(BROWSER)
        rig.refused = refused
        report = rig.run_send_variant(use_clipboard)
        assert_sent(rig, report)
        assert report["mode"] == "typing", report
        assert rig.actions() == [("write", TRANSCRIPT), ENTER], rig.actions()


def test_no_enter_when_the_typing_failed():
    def broken(text):
        raise OSError("nothing typed (simulated)")

    held, typed, fallback = (InsertRig(BROWSER) for _ in range(3))
    held.key_down = lambda key: key == "alt"
    typed._write = fallback._write = broken
    fallback.refused = (1,)
    for what, rig, use_clipboard in (("a modifier stays down", held, False),
                                     ("the typed route fails", typed, False),
                                     ("the fallback fails", fallback, True)):
        report = rig.run_send_variant(use_clipboard)
        assert (report["event"], report.get("kind")) == ("failed", "insertion"), (
            f"{what}: {report}")
        assert rig.actions() == [], f"{what}: {rig.actions()}"


CASES = [
    test_the_transcript_is_pasted_before_the_clipboard_is_restored,
    test_the_log_names_class_and_program_but_no_window_title,
    test_a_paste_that_lands_is_sent_once,
    test_a_slow_text_control_gets_time_not_a_second_paste,
    test_a_paste_that_did_not_land_is_sent_again_before_the_restore,
    test_a_retry_that_misses_too_is_reported_and_not_repeated,
    test_nothing_waits_after_the_restore_and_a_retry_is_measured_before_it,
    test_a_held_modifier_leaves_clipboard_and_keyboard_alone,
    test_the_modifiers_are_checked_again_right_before_ctrl_v,
    test_enter_follows_a_paste_that_landed_or_that_nobody_can_judge,
    test_no_enter_and_a_failed_insert_when_the_text_provably_did_not_arrive,
    test_a_dialog_that_took_the_focus_gets_neither_a_retry_nor_enter,
    test_another_programs_copy_is_replaced_before_the_paste,
    test_a_clipboard_that_stays_foreign_does_not_block_the_insert,
    test_enter_follows_a_typed_text_too,
    test_no_enter_when_the_typing_failed,
]


def main():
    failures = []
    for case in CASES:
        try:
            case()
            print(f"PASS  {case.__name__}")
        except AssertionError as e:
            failures.append(case.__name__)
            print(f"FAIL  {case.__name__}: {e}")
        except Exception as e:  # a crash is also a failure
            failures.append(case.__name__)
            print(f"ERROR {case.__name__}: {type(e).__name__}: {e}")

    if failures:
        print(f"\nFAIL: {len(failures)}/{len(CASES)} case(s) failed")
        return 1
    print(f"\nOK: all {len(CASES)} clipboard-insert cases pass "
          "(copy -> Ctrl+V -> restore, one retry only on a provable miss)")
    return 0


def test_all():
    """The pytest entry point (#242): the whole driver as one collected test."""
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
