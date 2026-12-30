#!/usr/bin/env python3
"""One dictation followed through the real code, from the microphone to the insert (#28).

    python3 test_dictation_path.py          # verify, exit non-zero on failure
    python3 test_dictation_path.py live     # only the cases with "live" in their name,
                                            # with the details of a known failure

The other drivers check one station each and fake its neighbours, so a mistake BETWEEN
two stations stays green there. Here everything between the edges is the shipped code:
the app with its own constructor, the recording loop, the hotkey callbacks, the crash
file, the WAV/MP3/transcript files, the output thread, the clipboard insert and the
Soniox Live client with its threads. Only the edges are fakes:

  Microphone    PyAudio and its stream
  Window        the program in front: `keyboard`, `pyperclip`, `pyautogui`
  LiveService   the far end of Soniox Live's WebSocket
  FileService   a file engine. The requests of the real ones are other drivers' ground.

Speech is a tone per letter. The microphone "speaks" a text, and the fake services read
it back out of the audio that really reached them. So the text in the window proves by
itself that the audio arrived complete, in order and at the right speed, and a failure
reads like what the user would have seen: "up to this " instead of "up to this word".
`speech()` says what a text needs for that. "#" is the click of the stop key, which the
app cuts off a saved recording but not off a live stream.

What the cases pin: each stop key delivers its own dictation in its own way, also behind
a slow, failed, silent or cancelled one, and while a lost microphone reconnects; pressed
outside a recording it inserts the text of the last one or nothing, never an older text
(#353); Soniox Live receives exactly what is recorded, and without it the text comes from
the saved file; and the audio survives an exit, a kill, a failed save or recovery and a
lost microphone. The rescue cases carry the most weight, because a broken rescue shows in
daily use only once a dictation is gone.

Each case runs in a process of its own, so a failed one can neither disturb the next nor
hang the run. Every wait is for a state, never for a time; PATIENCE only ends a wait
that has already failed. A failed case also shows what ended a thread of the app, and the
app's own last warnings, which often name the cause.

When you change this path:

  - A case in PENDING fails today in a known way. It counts as skipped while it fails in
    exactly that way. Any other failure is red, and so is a pass, so the entry cannot be
    forgotten.
  - "until #N" marks what the issue #N makes superfluous: delete it there.
  - Left open on purpose: what follows a paste that provably did not land (#255; this
    window gives no measurable answer).

Not covered: the start of the program (`run()`: registering hotkeys, arming what an
earlier run left behind), push-to-talk, the pause, the console's wording, what is said
while the Soniox Live connection is still opening and a cancel during its session (both
#251), network trouble during that session, and a dictation on top of three that are still
being transcribed.
"""
import ctypes
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import numpy as np
import soundfile as sf


# ---- import the app off Windows (as in test_typed_cap_wiring.py) -------------------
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
for _name in ("keyboard", "pyperclip", "pyaudio", "msvcrt",
              "pyautogui"):                                     # until #257: pyautogui
    sys.modules.setdefault(_name, types.ModuleType(_name))
keyboard, pyperclip, pyaudio, msvcrt, pyautogui = (
    sys.modules[n] for n in ("keyboard", "pyperclip", "pyaudio", "msvcrt", "pyautogui"))
pyaudio.paInt16, pyaudio.get_sample_size = 16, lambda fmt: 2
msvcrt.LK_NBLCK, msvcrt.LK_UNLCK, msvcrt.locking = 0, 0, lambda *a: None

# The directory this process may write to. A case's own lies inside the driver's, which
# therefore takes them all along when it is removed.
DRIVER_DISK = os.environ.get("TB_DICTATION_DISK")               # set in a case's process only
DISK = Path(tempfile.mkdtemp(prefix="tb_dictation_", dir=DRIVER_DISK))
LOG = DISK / "thoughtborne.log"

import config  # noqa: E402

# The app's modules copy these values when they are imported, so they are replaced for
# exactly that long.
with mock.patch.multiple(
        config, LOG_FILE=LOG, SCRIPT_DIR=DISK,
        ARCHIVE_FOLDER=DISK / "audio", TEXT_ARCHIVE_FOLDER=DISK / "transcripts",
        SONIOX_API_KEY="test-key",
        SIDECAR_FLUSH_SECONDS=0.05,
        AUDIO_STALL_TIMEOUT_SECONDS=60):    # a busy test machine is not a lost microphone
    import audio_handler as ah  # noqa: E402
    import transcriber as tr  # noqa: E402
    import thoughtborne as tb  # noqa: E402
sys.stdout, sys.stderr = tb.original_stdout, tb.original_stderr

PATIENCE = 20       # seconds until a wait counts as failed; no green run gets near it


# ---- speech ------------------------------------------------------------------------
CLICK = "#"
ALPHABET = CLICK + "abcdefghijklmnopqrstuvwxyz "


def speech(text, click=True):
    """`text` as microphone chunks, one per letter (64 ms).

    The last letter is held for two chunks and the click for four, because the app cuts
    300 ms off the end: the click's 256 and a little of what was said before it.
    An empty text is a second of silence."""
    if not text:
        return [bytes(2 * ah.CHUNK)] * 15
    letters = text + text[-1] + (CLICK * 4 if click else "")
    if any(a == b for a, b in zip(text, text[1:])):
        raise ValueError(f"{text!r}: a doubled letter is heard as one")
    if len(letters) < 13:
        raise ValueError(f"{text!r}: too short -- under 0.8 s the app cuts nothing off, "
                         "so a wrong cut would not show")
    phase = 2 * np.pi * np.arange(ah.CHUNK) / ah.CHUNK
    return [(9000 * np.sin(phase * (24 + 12 * ALPHABET.index(letter)))).astype("<i2").tobytes()
            for letter in letters]


def heard(samples, rate):
    """The text in this audio, read by the loudest pitch from one moment to the next."""
    text = ""
    for at in range(0, len(samples) - ah.CHUNK + 1, ah.CHUNK // 4):
        window = samples[at:at + ah.CHUNK]
        if np.abs(window).mean() < 0.12:        # silence, or half of it
            continue
        pitch = np.abs(np.fft.rfft(window * np.hanning(ah.CHUNK))).argmax() * rate / ah.RATE
        index = round((pitch - 24) / 12)
        letter = ALPHABET[index] if 0 <= index < len(ALPHABET) else "?"
        if not text.endswith(letter):
            text += letter
    return text


def heard_in(path):
    return heard(*sf.read(str(path)))


def heard_live(chunks):
    return heard(np.frombuffer(b"".join(chunks), "<i2") / 32768, ah.RATE)


# ---- the edges ---------------------------------------------------------------------
class Microphone:
    """PyAudio and its stream in one: delivers what was said, then nothing."""

    def __init__(self):
        self.said = deque()
        self.plugged = self.comes_back = True
        self.opening, self.held = False, None   # held: an Event that opening it waits for
        # Everything said has been read, and the loop has come back for more -- only then
        # is the last chunk filed and passed on.
        self.taken = True

    def say(self, text, click=True):
        self.said.extend(speech(text, click))
        self.taken = False

    def unplug(self, comes_back):
        """Reading fails until the app opens the device again, if that works at all."""
        self.plugged, self.comes_back = False, comes_back

    def open(self, **kw):
        self.opening = True
        if self.held:
            self.held.wait(PATIENCE)
        self.opening = False
        if not self.comes_back:
            raise OSError("[Errno -9999] Unanticipated host error")
        self.plugged = True
        return self

    def get_read_available(self):
        if not self.plugged:
            raise OSError("[Errno -9999] Unanticipated host error")
        if not self.said:
            self.taken = True
            return 0
        return ah.CHUNK

    def read(self, n, exception_on_overflow=False):
        return self.said.popleft()

    def get_default_input_device_info(self):
        return {"name": "Test microphone", "index": 0}

    def get_host_api_info_by_index(self, index):
        return {"deviceCount": 1}

    def terminate(self):
        pass

    stop_stream = close = terminate


class Window:
    """The program in front: what arrives in it, in order."""

    def __init__(self):
        self.got = []
        self.clipboard = "what the user had copied"

    def copy(self, text):
        self.clipboard = text

    def paste(self):
        return self.clipboard

    def write(self, text):
        self.got.append(("typed", text))

    def press(self, key):
        if key == "ctrl+v":
            self.got.append(("pasted", self.clipboard))
        elif key in ("enter", "return"):                        # until #257: "return"
            self.got.append("Enter")
        else:
            self.got.append(("pressed", key))


class FileService(tr.AbstractTranscriber):
    """A file engine that hears what is in the file. Like the real ones it never raises:
    an outage is an empty text plus a word through the error sink."""

    def __init__(self):
        super().__init__()
        self.down = False
        self.transcribed = []
        self.held = {}              # text -> Event its transcription waits for

    def get_name(self):
        return "File service (fake)"

    def test_transcription(self, path):
        return None

    def transcribe(self, path, duration, *, error_sink=None):
        text = heard_in(path)
        if text in self.held:
            self.held[text].wait(PATIENCE)
        self.transcribed.append(text)
        if self.down:
            error_sink.errored, error_sink.reason = True, "service-error"
            return ""
        return text


class LiveSession:
    """One WebSocket: collects the audio and answers the end of it with the text."""

    def __init__(self):
        self.audio = []
        self.answers = queue.Queue()
        self.closed = False

    def send(self, message):
        if self.closed:
            raise ConnectionError("send on a closed socket")
        if isinstance(message, bytes):
            self.audio.append(message)
        elif message == "":
            self.answers.put({"tokens": [{"text": heard_live(self.audio), "is_final": True}],
                              "finished": True})

    def recv(self, timeout=None):
        try:
            answer = self.answers.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError from None        # as the real one does
        if answer is None:
            raise ConnectionError("the socket was closed")
        return json.dumps(answer)

    def close(self):
        self.closed = True
        self.answers.put(None)


class LiveService:
    def __init__(self):
        self.down = False
        self.sessions = []

    def connect(self, url, **kw):
        if self.down:
            raise OSError("no connection")
        self.sessions.append(LiveSession())
        return self.sessions[-1]


# ---- the app between them ------------------------------------------------------------
class Desk:
    """The running app and its edges, at which a case speaks, presses keys and looks."""

    def __init__(self, live_engine=False):
        self.mic, self.window = Microphone(), Window()
        self.file, self.live = FileService(), LiveService()
        os.chdir(DISK)                                  # the app's temp files go there
        pyaudio.PyAudio = lambda: self.mic
        keyboard.send, keyboard.write = self.window.press, self.window.write
        pyautogui.press = self.window.press                     # until #257
        pyperclip.copy, pyperclip.paste = self.window.copy, self.window.paste
        for name in ("websockets", "websockets.sync", "websockets.sync.client"):
            sys.modules[name] = types.ModuleType(name)
        sys.modules["websockets.sync.client"].connect = self.live.connect
        tb.create_transcriber = lambda api: (
            tr.SonioxLiveTranscriber() if live_engine else self.file)
        tb.SonioxAsyncTranscriber = lambda: self.file   # what Soniox Live falls back to

        self.app = tb.ThoughtborneApp()
        self.app.recording_thread = threading.Thread(
            target=self.app.recording_loop_thread, daemon=True)
        self.app.recording_thread.start()

    def until(self, condition, otherwise):
        """Wait for a state; `otherwise` says what the user has if it never comes."""
        end = time.monotonic() + PATIENCE
        while not condition():
            assert time.monotonic() < end, otherwise
            time.sleep(0.005)

    def say(self, text, click=True):
        self.mic.say(text, click)
        self.until(lambda: self.mic.taken, "what is said is not recorded: "
                                           "the recording loop does not read the microphone")

    def record(self, text, click=True):
        self.app.on_start_recording()
        self.say(text, click)

    def dictate(self, text, stop_key):
        self.record(text)
        stop_key()

    def settle(self):
        """Wait until the app has nothing left to do: what is not there now never comes."""
        self.until(lambda: not any(t.is_alive() for t in self.app.active_threads)
                   and not self.app.output_manager.has_pending_output(),
                   "a dictation never gets done, and none after it arrives")
        assert self.app.recording_thread.is_alive(), (
            "the recording loop died: no more dictation until a restart")

    def inserted_again(self):
        """What the send key inserts, pressed while nothing is recording. The console has
        to say so when that is nothing, and only then."""
        def told():
            return LOG.read_text(encoding="utf-8").count("Nothing inserted")

        before, told_before = len(self.window.got), told()
        self.app.on_stop_recording_send()
        self.until(lambda: not self.app.output_manager.has_pending_output(),
                   "the text to insert again never arrives")
        got = self.window.got[before:]
        same(told() - told_before, 0 if got else 1,
             f"lines saying that nothing was inserted, for a press that inserted {got}")
        return got

    def files(self, pattern):
        return sorted(DISK.rglob(pattern))

    def until_crash_file_holds(self, text, click=True):
        spoken = b"".join(speech(text, click))
        self.until(lambda: spoken in [p.read_bytes() for p in self.files("*.partial")],
                   f"{text!r} would be lost: no crash file holds it for the next start")
        return spoken


def offered_for_retry():
    """The recordings the next start of the app would offer for Ctrl+Alt+R, as text."""
    return [heard_in(path) for path, _, _ in ah.recover_salvaged_recordings()]


def same(got, want, what):
    assert got == want, f"{what}\n    got   {got}\n    want  {want}"


# ---- the cases -----------------------------------------------------------------------
def case_every_stop_key_delivers_its_dictation():
    desk = Desk()
    app = desk.app
    desk.dictate("prepared", app.on_stop_recording_no_insert)
    desk.settle()
    same(desk.window.got, [], "a dictation kept for later must not arrive by itself")
    desk.record("never mind")
    app.on_cancel_recording()                   # as if it had never been
    app.on_stop_recording_clipboard()           # nothing is recording: insert it now
    desk.settle()
    desk.dictate("with paste", app.on_stop_recording_clipboard)
    desk.dictate("with enter", app.on_stop_recording_send)
    desk.dictate("typed keys", app.on_stop_recording_keyboard)
    desk.settle()
    same(desk.window.got,
         [("pasted", "prepared"), ("pasted", "with paste"), ("pasted", "with enter"), "Enter",
          ("typed", "typed keys")],
         "what arrived in the window")

    spoken = ["prepared", "with paste", "with enter", "typed keys"]
    same([heard_in(p) for p in desk.files("voice_*.mp3")], spoken, "the archived audio")
    same([p.read_text(encoding="utf-8").strip() for p in desk.files("transcripts/*.txt")],
         spoken, "the archived transcripts")
    same([p.name for kind in ("*.partial", "*.needsretry", "output_*") for p in desk.files(kind)],
         [], "files left behind by dictations that are over")


def case_a_slow_dictation_is_not_overtaken():
    desk = Desk()
    answer = desk.file.held["the slow one"] = threading.Event()
    desk.dictate("the slow one", desk.app.on_stop_recording_clipboard)
    desk.dictate("quick one", desk.app.on_stop_recording_clipboard)
    desk.until(lambda: sum(t.is_alive() for t in desk.app.active_threads) < 2,
               "a dictation is not transcribed while the one before it still is")
    same(desk.file.transcribed, ["quick one"], "transcribed while the slow one still waits")
    answer.set()
    desk.settle()
    same(desk.window.got, [("pasted", "the slow one"), ("pasted", "quick one")],
         "what arrived in the window")
    same(desk.inserted_again(), [("pasted", "quick one"), "Enter"],
         "inserted again, although the slow one was transcribed last")


def case_only_the_last_dictation_is_inserted_again():
    desk = Desk()
    app = desk.app
    same(desk.inserted_again(), [], "inserted before anything was dictated")
    desk.dictate("first words", app.on_stop_recording_clipboard)
    desk.settle()
    for _ in range(2):
        same(desk.inserted_again(), [("pasted", "first words"), "Enter"], "inserted again")

    answer = desk.file.held["next words"] = threading.Event()
    desk.dictate("next words", app.on_stop_recording_no_insert)
    same(desk.inserted_again(), [], "inserted while the last dictation is still transcribed")
    answer.set()
    desk.settle()
    same(desk.inserted_again(), [("pasted", "next words"), "Enter"],
         "inserted once the last dictation is transcribed")

    desk.file.down = True
    desk.dictate("lost words", app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.inserted_again(), [], "inserted after the last dictation failed")
    desk.file.down = False
    app.on_retry_last_failed()
    desk.settle()
    same(desk.inserted_again(), [("pasted", "lost words"), "Enter"],
         "inserted after the retry of the failed dictation")

    desk.dictate("", app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.inserted_again(), [], "inserted after a silent recording")


def case_an_older_dictation_done_first_is_not_inserted_again():
    desk = Desk()
    older, newer = threading.Event(), threading.Event()
    desk.file.held = {"older words": older, "newer words": newer}
    desk.dictate("older words", desk.app.on_stop_recording_no_insert)
    desk.dictate("newer words", desk.app.on_stop_recording_no_insert)
    older.set()
    desk.until(lambda: sum(t.is_alive() for t in desk.app.active_threads) < 2,
               "the older dictation never gets done")
    same(desk.inserted_again(), [], "inserted while the newer dictation is still transcribed")
    newer.set()
    desk.settle()
    same(desk.inserted_again(), [("pasted", "newer words"), "Enter"],
         "inserted once both are transcribed")


def case_a_slow_retry_is_not_inserted_again_after_a_newer_dictation():
    desk = Desk()
    desk.file.down = True
    desk.dictate("lost words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    desk.file.down = False
    answer = desk.file.held["lost words"] = threading.Event()
    desk.app.on_retry_last_failed()
    desk.dictate("newer words", desk.app.on_stop_recording_clipboard)
    desk.until(lambda: sum(t.is_alive() for t in desk.app.active_threads) < 2,
               "the newer dictation is not transcribed while the retry still is")
    answer.set()
    desk.settle()
    same(desk.inserted_again(), [("pasted", "newer words"), "Enter"],
         "inserted again, although the retry was transcribed last")


def case_without_a_microphone_no_older_dictation_is_inserted_again():
    desk = Desk()
    app = desk.app
    desk.dictate("first words", app.on_stop_recording_no_insert)
    desk.settle()
    desk.record("up to this word", click=False)
    desk.mic.unplug(comes_back=False)
    desk.until(lambda: desk.files("*.needsretry"), "the lost recording is never saved")
    same(desk.inserted_again(), [], "inserted after the microphone was lost while recording")
    desk.settle()
    app.on_retry_last_failed()
    desk.settle()
    same(desk.inserted_again(), [("pasted", "up to this word"), "Enter"],
         "inserted after the retry of the lost recording")
    app.on_start_recording()                    # the microphone is still gone
    same(desk.inserted_again(), [], "inserted after a start without a microphone")


def case_a_failed_dictation_can_be_retried():
    desk = Desk()
    desk.file.down = True
    desk.dictate("lost words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    desk.file.down = False
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "next words")],
         "after a failed dictation the next one must arrive as usual")
    same(offered_for_retry(), ["lost words"], "what the next start offers for a retry")
    desk.app.on_retry_last_failed()
    desk.settle()
    same(desk.window.got, [("pasted", "next words"), ("pasted", "lost words")],
         "what arrived in the window after the retry")


def case_a_silent_dictation_does_not_block_the_next():
    desk = Desk()
    desk.dictate("", desk.app.on_stop_recording_clipboard)
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "next words")], "what arrived in the window")


def case_live_dictations_reach_soniox_whole():
    desk = Desk(live_engine=True)
    for text in ("live words", "more of them"):
        desk.dictate(text, desk.app.on_stop_recording_clipboard)
        desk.settle()
        assert desk.live.sessions, (
            "the start opened no live session: the text came late, from the saved file")
        sent = [chunk for chunk in desk.live.sessions[-1].audio
                if any(chunk)]                  # without the silence sent to end the session
        spoken = speech(text)
        if len(sent) == len(spoken) + 1 and sent[-1] == sent[-2]:
            sent.pop()                          # until #251: the last chunk can go out twice
        assert b"".join(sent) == b"".join(spoken), (
            f"Soniox Live must receive what was recorded, complete and in order; of "
            f"{len(spoken)} chunks it got {len(sent)}, heard as {heard_live(sent)!r}")
    same(desk.file.transcribed, [], "texts that came from the file engine instead of live")
    same(desk.window.got, [("pasted", "live words#"), ("pasted", "more of them#")],
         "what arrived in the window")
    same([heard_in(p) for p in desk.files("voice_*.mp3")], ["live words", "more of them"],
         "the archived audio")


def case_without_a_live_connection_the_saved_file_is_transcribed():
    desk = Desk(live_engine=True)
    desk.live.down = True
    desk.dictate("live words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")


def case_two_quick_live_dictations_do_not_mix():
    """The second dictation starts while the first is still being saved."""
    desk = Desk(live_engine=True)
    saving, go_on = threading.Event(), threading.Event()

    def slow_write(*args, **kw):
        saving.set()
        go_on.wait(PATIENCE)
        sf.write(*args, **kw)

    ah.sf = types.SimpleNamespace(read=sf.read, write=slow_write)
    desk.dictate("first words", desk.app.on_stop_recording_clipboard)
    desk.until(saving.is_set, "the first dictation is never saved")
    desk.record("the second one", click=False)
    go_on.set()
    desk.until(lambda: desk.window.got, "the first dictation never arrives")
    desk.say(" and its end")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    # Live or from the saved file, either way is fine here. Only a live text has the click.
    same([text.strip(CLICK) for _, text in desk.window.got],
         ["first words", "the second one and its end"], "what arrived in the window")


def case_exit_during_a_recording_keeps_it():
    desk = Desk(live_engine=True)
    desk.record("almost gone")
    desk.app.on_exit_program()
    same(desk.window.got, [], "an exit inserts nothing")
    same([p.name for p in desk.files("*.partial")], [],
         "crash files left behind: the next start would recover the same audio again")
    same(offered_for_retry(), ["almost gone"], "what the next start offers for a retry")


def case_a_failed_save_keeps_the_audio():
    desk = Desk()
    with mock.patch.object(sf, "write", side_effect=RuntimeError("disk full")):
        desk.dictate("not saved yet", desk.app.on_stop_recording_clipboard)
        desk.settle()
        desk.until_crash_file_holds("not saved yet")
        desk.record("lost at the exit")
        desk.app.on_exit_program()
        desk.until_crash_file_holds("lost at the exit")


def kill_while_recording(text):
    """Leave behind what a process killed in the middle of a recording leaves: the archive
    folder as it is once the crash file has caught up. The next start will look there."""
    desk = Desk()
    desk.record(text, click=False)
    spoken = desk.until_crash_file_holds(text, click=False)
    ah.ARCHIVE_FOLDER = shutil.copytree(DISK / "audio", DISK / "after the kill")
    return spoken


def case_a_killed_recording_is_recovered():
    kill_while_recording("broken on the way")
    same([heard_in(path) for path, _, _ in ah.recover_partial_files()], ["broken on the way"],
         "what the next start recovers")
    same(offered_for_retry(), ["broken on the way"], "what it offers for a retry")
    same(list(ah.ARCHIVE_FOLDER.glob("*.partial*")), [], "crash files left behind")


def case_a_failed_recovery_keeps_the_audio():
    spoken = kill_while_recording("broken on the way")
    with mock.patch.object(sf, "write", side_effect=RuntimeError("no encoder")):
        same(ah.recover_partial_files(), [], "what the next start recovers without an encoder")
    assert spoken in [p.read_bytes() for p in ah.ARCHIVE_FOLDER.glob("*.partial*")], (
        "the recording is lost for good: its bytes did not survive the failed recovery")


def check_recording_so_far(desk, text):
    """The microphone is gone: the recording must end by itself and lose nothing."""
    desk.until(lambda: desk.files("*.needsretry"),
               "the microphone is lost, and what was dictated so far is not saved")
    desk.settle()
    same(desk.window.got, [], "a lost microphone inserts nothing")
    same([p.name for p in desk.files("*.partial")], [],
         "crash files left behind: the next start would recover the same audio again")
    same(offered_for_retry(), [text], "what the next start offers for a retry")
    desk.app.on_retry_last_failed()
    desk.settle()
    same(desk.window.got, [("pasted", text)], "what arrived in the window after the retry")


def case_an_unplugged_microphone_keeps_the_dictation():
    desk = Desk(live_engine=True)
    desk.record("up to this word", click=False)
    desk.mic.unplug(comes_back=False)
    check_recording_so_far(desk, "up to this word")


def case_a_stalled_microphone_keeps_the_dictation():
    desk = Desk()
    ah.AUDIO_STALL_TIMEOUT_SECONDS = 0.5
    desk.mic.say("up to this word", click=False)    # before the start: no pause to stall in
    desk.app.on_start_recording()
    check_recording_so_far(desk, "up to this word")


def case_a_lost_microphone_and_a_failed_save_keep_the_audio():
    desk = Desk()
    desk.record("up to this word", click=False)
    with mock.patch.object(sf, "write", side_effect=RuntimeError("disk full")) as write:
        desk.mic.unplug(comes_back=False)
        desk.until(lambda: write.called,
                   "the microphone is lost, and nothing tries to save what was dictated so far")
        desk.settle()
        desk.until_crash_file_holds("up to this word", click=False)


def case_a_reconnected_microphone_goes_on_recording():
    desk = Desk()
    desk.record("before the gap", click=False)
    desk.mic.unplug(comes_back=True)
    desk.until(lambda: desk.mic.plugged, "the app never opens the microphone again")
    desk.say(" and after it")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [("pasted", "before the gap and after it")],
         "what arrived in the window")


def case_a_stop_while_the_microphone_reconnects_delivers_the_recording():
    desk = Desk()
    recorder = desk.app.audio_recorder
    desk.dictate("older words", desk.app.on_stop_recording_no_insert)
    desk.settle()
    arrived = []
    for text, comes_back in (("until it came back", True), ("until it was gone", False)):
        desk.record(text)
        reopened = desk.mic.held = threading.Event()
        desk.mic.unplug(comes_back)
        desk.until(lambda: desk.mic.opening, "the app never opens the microphone again")
        # In a thread of its own, as in the app: the stop waits for the reconnect to end.
        stop = threading.Thread(target=desk.app.on_stop_recording_clipboard)
        stop.start()
        desk.until(lambda: not (stop.is_alive() and recorder.is_recording),
                   "the stop key does nothing while the microphone reconnects")
        reopened.set()
        stop.join()
        desk.settle()
        arrived.append(("pasted", text))
        same(desk.window.got, arrived, f"what arrived in the window (comes back: {comes_back})")
    same([heard_in(p) for p in desk.files("voice_*.mp3")],
         ["older words", "until it came back", "until it was gone"], "the archived audio")


CASES = {name.removeprefix("case_"): case for name, case in list(globals().items())
         if name.startswith("case_")}
PENDING = {     # case -> why it fails, and what it says when it fails for that reason
    "two_quick_live_dictations_do_not_mix": (                   # until #251: this entry
        "until #251, the first of the two arrives with the words of the second",
        "got   ['the second one', 'the second one and its end']"),
}


# ---- running them --------------------------------------------------------------------
def run_here(name):
    """Run one case in this process and end it, whatever threads the app still has."""
    threading.excepthook = lambda died: traceback.print_exception(
        died.exc_value, file=sys.stdout)        # stderr also holds the app's console
    failed = True
    try:
        CASES[name]()
        failed = False
    except AssertionError as e:
        print(e)
    except BaseException:
        traceback.print_exc(file=sys.stdout)
    if failed:
        complaints = [line for line in LOG.read_text(encoding="utf-8").splitlines()
                      if " - WARNING - " in line or " - ERROR - " in line]
        for line in complaints[-6:]:
            print("app: " + line)
    sys.stdout.flush()
    os._exit(failed)


def run_apart(name):
    """Run one case in a process of its own; return whether it passed and what it said."""
    try:
        done = subprocess.run(
            [sys.executable, os.path.abspath(__file__), name],
            env={**os.environ, "TB_DICTATION_DISK": str(DISK), "PYTHONIOENCODING": "utf-8"},
            stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace",
            timeout=6 * PATIENCE)
    except subprocess.TimeoutExpired:
        return False, "the case hangs"
    return done.returncode == 0, (done.stdout or done.stderr[-2000:]
                                  or f"the case's process died, exit code {done.returncode}")


def main(wanted=""):
    names = [name for name in CASES if wanted in name]
    if not names:
        print(f"FAIL: no case has {wanted!r} in its name")
        return 1
    failed = []
    with ThreadPoolExecutor(4) as pool:
        for name, (passed, said) in zip(names, pool.map(run_apart, names)):
            details = "".join(f"\n      {line}" for line in said.splitlines())
            reason, symptom = PENDING.get(name, (None, None))
            if reason and not passed and symptom in said:
                print(f"(skipped {name}: {reason})" + (details if wanted else ""))
            elif reason and passed:
                failed.append(name)
                print(f"FAIL  {name}: passes now -- take it out of PENDING, unless another "
                      "live case fails (without a live text there is nothing to mix)")
            elif not passed:
                failed.append(name)
                print(f"FAIL  {name}{details}")
            else:
                print(f"PASS  {name}")
    shutil.rmtree(DISK, ignore_errors=True)
    if failed:
        print(f"\nFAIL: {len(failed)} of {len(names)} dictation-path cases failed")
        return 1
    known = sum(name in PENDING for name in names)
    print(f"\nOK: {len(names) - known} dictation-path cases pass"
          + (f", {known} known to fail" if known else ""))
    return 0


def test_all():
    """The pytest entry point: the whole driver as one collected test."""
    assert main() == 0


if __name__ == "__main__":
    if DRIVER_DISK:
        run_here(sys.argv[1])
    sys.exit(main(*sys.argv[1:2]))
