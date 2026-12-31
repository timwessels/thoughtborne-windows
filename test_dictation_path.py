#!/usr/bin/env python3
"""One dictation followed through the real code, from the microphone to the insert (#28).

    python3 test_dictation_path.py          # verify, exit non-zero on failure
    python3 test_dictation_path.py live     # only the cases with "live" in their name,
                                            # with the details of a known failure

The other drivers check one station each and fake its neighbours, so a mistake BETWEEN
two stations stays green there. Here everything between the edges is the shipped code:
the app with its own constructor, the recording loop, the hotkey callbacks, the crash
file, the WAV/MP3/transcript files, the output thread, the clipboard insert and the
Soniox Live client with its thread. Only the edges are fakes:

  Microphone    PyAudio and its stream
  Window        the program in front: `keyboard`, `pyperclip`
  LiveService   the far end of Soniox Live's WebSocket
  FileService   a file engine. The requests of the real ones are other drivers' ground;
                one case runs them behind a faked network, for what they log.

Speech is a tone per letter. The microphone "speaks" a text, and the fake services read
it back out of the audio that really reached them. So the text in the window proves by
itself that the audio arrived complete, in order and at the right speed, and a failure
reads like what the user would have seen: "up to this " instead of "up to this word".
`speech()` says what a text needs for that. "#" is the click of the stop key, which the
app cuts off a saved recording but not off a live stream.

What the cases pin: each stop key delivers its own dictation in its own way, also behind
a slow, failed, silent or cancelled one, and while a lost microphone reconnects; pressed
outside a recording it inserts the text of the last one or nothing, never an older text
(#353); Soniox Live receives exactly what is recorded and its text is whole, or the text
comes from the saved file, while no hotkey waits for the network (#251); the audio
survives an exit, a kill, a failed save or recovery and a lost microphone; and a silent
or lost microphone sets off the alarm, once per recording (#119). The engine selected
when a recording stops transcribes all of it, whichever engine was selected while it ran,
and a selection that fails is heard and changes nothing (#355, D-038). The rescue
cases carry the most weight, because a broken rescue shows in daily use only once a
dictation is gone. The live cases come next: hardly anyone here dictates that way, so
daily use would not show a mistake there.

And the log (D-036): after every case it must hold nothing that was dictated or copied, so
a debug line added later with an excerpt in it turns the case red that reaches it. Two
more cases make the log unwritable and block its rotation; the dictation must not notice.

Each case runs in a process of its own, so a failed one can neither disturb the next nor
hang the run. Every wait is for a state, never for a time; PATIENCE only ends a wait
that has already failed. A failed case also shows what ended a thread of the app, and the
app's own last warnings, which often name the cause.

When you change this path:

  - A case in PENDING fails today in a known way. It counts as skipped while it fails in
    exactly that way. Any other failure is red, and so is a pass, so the entry cannot be
    forgotten.
  - "until #N" marks what the issue #N makes superfluous: delete it there.

Not covered: the start of the program (`run()`: registering hotkeys, arming what an
earlier run left behind), the push-to-talk gesture itself, the pause without Soniox Live
apart from an engine selected in it, the console's wording, the real `websockets` library, and a dictation on top
of three that are still being transcribed.
"""
import ctypes
import json
import logging
import os
import queue
import re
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

import groq
import httpx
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
for _name in ("keyboard", "pyperclip", "pyaudio", "msvcrt"):
    sys.modules.setdefault(_name, types.ModuleType(_name))
keyboard, pyperclip, pyaudio, msvcrt = (
    sys.modules[n] for n in ("keyboard", "pyperclip", "pyaudio", "msvcrt"))
pyaudio.paInt16, pyaudio.get_sample_size = 16, lambda fmt: 2
TONES = []                      # alarms played; the fake keeps a real Windows quiet as well
sys.modules["winsound"] = types.SimpleNamespace(
    SND_MEMORY=4, SND_NODEFAULT=2, PlaySound=lambda sound, flags: TONES.append(sound))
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
        SONIOX_API_KEY="test-key", MIC_ALARM_ENABLED=True,
        SIDECAR_FLUSH_SECONDS=0.05,
        # a busy test machine is neither a lost microphone nor a dead line
        AUDIO_STALL_TIMEOUT_SECONDS=60, SONIOX_LIVE_FINALIZE_TIMEOUT=60):
    import audio_handler as ah  # noqa: E402
    import transcriber as tr  # noqa: E402
    import thoughtborne as tb  # noqa: E402
sys.stdout, sys.stderr = tb.original_stdout, tb.original_stderr

PATIENCE = 20       # seconds until a wait counts as failed; no green run gets near it


# ---- speech ------------------------------------------------------------------------
CLICK = "#"
ALPHABET = CLICK + "abcdefghijklmnopqrstuvwxyz "
SAID = ["what the user had copied"]     # nothing of this may get into the log (D-036)


def speech(text, click=True):
    """`text` as microphone chunks, one per letter (64 ms).

    The last letter is held for two chunks and the click for four, because the app cuts
    300 ms off the end: the click's 256 and a little of what was said before it.
    An empty text is a second of silence."""
    if not text:
        return [bytes(2 * ah.CHUNK)] * 15
    SAID.append(text)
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


def heard_live(chunks, rate=ah.RATE):
    return heard(np.frombuffer(b"".join(chunks), "<i2") / 32768, rate)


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
        self.clipboard = SAID[0]

    def copy(self, text):
        self.clipboard = text

    def paste(self):
        return self.clipboard

    def write(self, text):
        self.got.append(("typed", text))

    def press(self, key):
        if key == "ctrl+v":
            self.got.append(("pasted", self.clipboard))
        elif key == "enter":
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


PART = [{"text": "only a pa", "is_final": True}]     # an answer before the end of the audio


class LiveSession:
    """One WebSocket: collects the audio and answers the end of it with the text, heard at
    the announced rate. What the real service also sends comes along and is no text: words
    it still revises, and the marks of an endpoint and of the finalize.

    As in the real library, a send holds a lock while the line takes nothing more, and
    close() waits for that lock. Only taking the socket away ends such a send, and it
    takes both calls: shutdown() alone does it on Linux, close() alone on Windows."""

    def __init__(self, service):
        self.service = service
        self.audio, self.rate = [], None
        self.answers = queue.Queue()
        self.closed = self.shut = self.gone = False
        self.sending = threading.Lock()
        self.sender = None
        self.socket = types.SimpleNamespace(shutdown=self._shutdown, close=self._take_away)

    def _shutdown(self, how):
        self.shut = True

    def _take_away(self):
        if self.shut:
            self.gone = True
            self.answers.put(None)

    def send(self, message):
        self.sender = threading.current_thread()
        with self.sending:
            while self.service.stuck and not self.gone:
                time.sleep(0.002)
        if self.closed or self.gone:
            raise ConnectionError("send on a closed socket")
        if isinstance(message, bytes):
            self.audio.append(message)
        elif message == "":
            self.answers.put({"tokens": [{"text": "a guess", "is_final": False}]})
            self.answers.put({"tokens": [{"text": text, "is_final": True} for text in
                                         (heard_live(self.audio, self.rate), "<end>", "<fin>")],
                              "finished": True})
        elif "finalize" in message and self.service.breaks_at_the_end:
            self.answers.put({"tokens": PART})
            self.answers.put(None)
            raise ConnectionError("the line broke")
        elif "finalize" in message and self.service.finishes_early:
            self.answers.put({"tokens": PART, "finished": True})
        elif "model" in message:
            self.rate = json.loads(message)["sample_rate"]
            if self.service.rejects_the_key:
                self.answers.put({"error_code": 401, "error_message": "unauthenticated"})

    def recv(self, timeout=None):
        try:
            answer = self.answers.get(timeout=timeout)
        except queue.Empty:
            raise TimeoutError from None        # as the real one does
        if answer is None:
            # A sender of its own notices the break first: in this order it went unnoticed.
            if self.sender is not threading.current_thread():
                self.sender.join(PATIENCE)
            raise ConnectionError("the socket was closed")
        return json.dumps(answer)

    def close(self):
        with self.sending:
            self.closed = True
        self.answers.put(None)


class LiveService:
    def __init__(self):
        self.down = self.rejects_the_key = self.breaks_at_the_end = self.finishes_early = False
        self.stuck = False                      # the line takes nothing more
        self.held = None                        # an Event that a connection waits for
        self.asked = 0                          # connections asked for
        self.sessions = []

    def connect(self, url, **kw):
        held = self.held
        self.asked += 1
        if held:
            held.wait()                         # the case itself ends it, or fails
        if self.down:
            raise OSError("no connection")
        self.sessions.append(LiveSession(self))
        return self.sessions[-1]

    def left_open(self):
        return ([session for session in self.sessions if not session.closed]
                + [t.name for t in threading.enumerate() if t.name.startswith("SonioxLive")])


# ---- the app between them ------------------------------------------------------------
class Desk:
    """The running app and its edges, at which a case speaks, presses keys and looks."""

    def __init__(self, live_engine=False, no_key=()):
        self.mic, self.window = Microphone(), Window()
        self.file, self.groq, self.live = FileService(), FileService(), LiveService()
        self.no_key = set(no_key)                       # .env keys that are missing
        self.built = []                                 # engines built, by their ids
        os.chdir(DISK)                                  # the app's temp files go there
        pyaudio.PyAudio = lambda: self.mic
        keyboard.send, keyboard.write = self.window.press, self.window.write
        pyperclip.copy, pyperclip.paste = self.window.copy, self.window.paste
        for name in ("websockets", "websockets.sync", "websockets.sync.client"):
            sys.modules[name] = types.ModuleType(name)
        sys.modules["websockets.sync.client"].connect = self.live.connect
        tb.create_transcriber = self.build
        tb.DEFAULT_API, tb.DEFAULT_API_IS_EXPLICIT = (
            "soniox-live" if live_engine else "elevenlabs"), True
        tb.SonioxAsyncTranscriber = lambda: self.file   # what Soniox Live falls back to

        self.app = tb.ThoughtborneApp()
        self.app.recording_thread = threading.Thread(
            target=self.app.recording_loop_thread, daemon=True)
        self.app.recording_thread.start()

    def build(self, api):
        key = config.API_KEY_ENV[api]
        if key in self.no_key:
            raise tr.MissingAPIKeyError(key, api)
        self.built.append(api)
        return (tr.SonioxLiveTranscriber() if api == "soniox-live"
                else self.groq if "groq" in api else self.file)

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

    def press(self, key):
        """Press a key that has to come back whatever the network does."""
        pressed = threading.Thread(target=key, daemon=True)
        pressed.start()
        self.until(lambda: not pressed.is_alive(), f"{key.__name__} waits for the network, "
                                                   "and no other hotkey works meanwhile")

    def select(self, api):
        def engine_key():
            self.app.select_engine(api)
        self.press(engine_key)

    def push_to_talk(self):
        """Start a recording as the gesture does: on the recording loop."""
        self.on_the_loop(self.app._ptt_start_recording)

    def on_the_loop(self, step):
        """Run `step` there once; the Event returned is set when it is done."""
        gesture, done = [step], threading.Event()

        def tick():
            if gesture:
                gesture.pop()()
                done.set()

        self.app._ptt_tick = tick
        return done

    def release_push_to_talk(self):
        """No key clicks here, so four chunks of silence stand in for the click. The loop
        looks at the gesture between two chunks: the last one makes it look."""
        quiet = bytes(2 * ah.CHUNK)
        self.mic.said.extend([quiet] * 3)
        self.mic.taken = False
        self.until(lambda: self.mic.taken, "the recording loop does not read the microphone")
        stopped = self.on_the_loop(self.app._ptt_stop_and_insert)
        self.mic.said.append(quiet)
        self.until(stopped.is_set, "the released key does not stop the recording")

    def record(self, text, click=True):
        self.app.on_start_recording()
        self.say(text, click)

    def dictate(self, text, stop_key):
        self.record(text)
        stop_key()

    def say_on_a_stuck_line(self, text, click=True):
        """From here on the live line takes nothing more; returns while a send hangs in it."""
        self.live.stuck = True
        self.say(text, click)
        self.until(lambda: self.live.sessions[-1].sending.locked(),
                   "nothing is being sent to Soniox Live")

    def settle(self):
        """Wait until the app has nothing left to do: what is not there now never comes."""
        self.until(lambda: not any(t.is_alive() for t in self.app.active_threads)
                   and not self.app.output_manager.has_pending_output(),
                   "a dictation never gets done, and none after it arrives")
        if not self.app.audio_recorder.is_recording:
            self.until(lambda: not self.live.left_open(),
                       "a live session outlives its dictation")
            assert self.app._active_live_transcriber is None, "the app holds on to a session"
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


def in_the_log():
    """What the log holds of anything dictated or copied, as pieces of ten letters. Shorter
    ones would also match the log's own words."""
    log = "".join(p.read_text(encoding="utf-8") for p in DISK.glob("thoughtborne.log*"))
    return {text[at:at + 10] for text in SAID for at in range(max(1, len(text) - 9))
            if text[at:at + 10] in log}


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
    same(re.findall(r"Text of seq: (\S+)\)", LOG.read_text(encoding="utf-8")),
         ["0", "0", "1", "3"], "the recordings the log names for the texts inserted again")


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
    desk.dictate("lost words", desk.app.on_stop_recording_send)  # no text, so no Enter either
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
    desk.dictate("", desk.app.on_stop_recording_send)            # no text, so no Enter either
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


def save_waits(desk):
    """Stop a live dictation and hold it in its save; the Event returned lets it go on."""
    saving, go_on = threading.Event(), threading.Event()

    def slow_write(*args, **kw):
        saving.set()
        go_on.wait(PATIENCE)
        sf.write(*args, **kw)

    ah.sf = types.SimpleNamespace(read=sf.read, write=slow_write)
    desk.dictate("first words", desk.app.on_stop_recording_clipboard)
    desk.until(saving.is_set, "the first dictation is never saved")
    return go_on


# More than the 50 chunks that Soniox Live once held back at most.
LONG = "the quick brown fox jumps over a lazy dog and then it runs back home again"


def case_two_quick_live_dictations_do_not_mix():
    """The second dictation starts while the first is still being saved. It is the longer
    one by far, so a list of chunks shared by both would show in the first text."""
    desk = Desk(live_engine=True)
    go_on = save_waits(desk)
    desk.record(LONG, click=False)
    go_on.set()
    desk.until(lambda: desk.window.got, "the first dictation never arrives")
    desk.say(" and its end")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same([text for _, text in desk.window.got],
         ["first words#", LONG + " and its end#"], "what arrived in the window")


def case_a_live_dictation_started_while_the_microphone_closes_keeps_its_words():
    """The stop key waits for the microphone to close when push-to-talk starts the next one."""
    desk = Desk(live_engine=True)
    ah.AUDIO_CLOSE_LOCK_TIMEOUT = PATIENCE      # the case itself ends the close
    desk.record("first words")
    closed = threading.Event()
    desk.mic.close = lambda: closed.wait(PATIENCE)
    stop = threading.Thread(target=desk.app.on_stop_recording_clipboard)
    stop.start()
    desk.until(lambda: not desk.app.audio_recorder.is_recording, "the stop key does nothing")
    desk.push_to_talk()
    desk.until(lambda: len(desk.live.sessions) == 2, "the next start opens no live session")
    desk.say(LONG, click=False)
    closed.set()
    stop.join()
    desk.until(lambda: desk.window.got, "the first dictation never arrives")
    desk.say(" and its end")
    desk.app.on_stop_recording_clipboard()
    desk.until(lambda: len(desk.window.got) == 2, "the second dictation never arrives")
    same([text for _, text in desk.window.got],
         ["first words#", LONG + " and its end#"], "what arrived in the window")
    desk.settle()


def case_a_cancelled_live_dictation_leaves_the_one_before_it_alone():
    desk = Desk(live_engine=True)
    go_on = save_waits(desk)
    desk.record("never mind")
    desk.app.on_cancel_recording()
    go_on.set()
    desk.settle()
    same(desk.window.got, [("pasted", "first words#")], "what arrived in the window")


def live_words_before_the_connection(start):
    desk = Desk(live_engine=True)
    desk.live.held = threading.Event()
    start(desk)
    desk.until(lambda: desk.app.audio_recorder.is_recording and desk.live.asked,
               "the start asks for no live connection")
    desk.say(LONG)
    desk.live.held.set()
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.file.transcribed, [], "texts that came from the file engine instead of live")
    same(desk.window.got, [("pasted", LONG + "#")], "what arrived in the window")


def case_live_words_before_the_connection_count():
    live_words_before_the_connection(lambda desk: desk.press(desk.app.on_start_recording))


def case_live_words_before_the_connection_count_with_push_to_talk():
    live_words_before_the_connection(Desk.push_to_talk)


def live_connection_too_late(start):
    desk = Desk(live_engine=True)
    tr.SONIOX_LIVE_FINALIZE_TIMEOUT = 0.3
    desk.live.held = threading.Event()
    start(desk)
    desk.until(lambda: desk.app.audio_recorder.is_recording and desk.live.asked,
               "the start asks for no live connection")
    desk.say("live words")
    desk.app.on_stop_recording_clipboard()
    desk.until(lambda: desk.window.got, "without a connection no text arrives at all")
    desk.live.held.set()                        # the connection stands after all
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")


def case_live_connection_too_late_for_the_text():
    live_connection_too_late(lambda desk: desk.press(desk.app.on_start_recording))


def case_live_connection_too_late_for_the_text_with_push_to_talk():
    live_connection_too_late(Desk.push_to_talk)


def case_live_session_that_cannot_start_with_push_to_talk():
    desk = Desk(live_engine=True)
    desk.app._ptt = gesture = object()          # its rules are test_ptt_detector.py's ground
    with mock.patch.object(tr.SonioxLiveTranscriber, "start_session",
                           side_effect=RuntimeError("can't start new thread")) as start:
        desk.push_to_talk()
        desk.until(lambda: start.called, "the start asks for no live session")
        desk.say("live words")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")
    assert desk.app._ptt is gesture, "push-to-talk is off until a restart"


def case_live_congestion_leaves_no_gap():
    desk = Desk(live_engine=True)
    desk.record("before the jam ", click=False)
    desk.say_on_a_stuck_line(LONG)
    desk.live.stuck = False
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [("pasted", "before the jam " + LONG + "#")],
         "what arrived in the window")


def case_live_line_stuck_at_the_stop():
    desk = Desk(live_engine=True)
    tr.SONIOX_LIVE_FINALIZE_TIMEOUT = 0.3
    desk.record("before the jam ", click=False)
    desk.say_on_a_stuck_line("never mind")
    desk.press(desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "before the jam never mind")],
         "what arrived in the window")


def case_live_break_at_the_stop():
    desk = Desk(live_engine=True)
    desk.live.breaks_at_the_end = True
    desk.dictate("live words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")


def case_live_finished_before_the_end_was_sent():
    desk = Desk(live_engine=True)
    desk.live.finishes_early = True
    desk.dictate("live words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")


def case_live_finished_before_all_audio_was_sent():
    desk = Desk(live_engine=True)
    desk.record("before the jam ", click=False)
    desk.say_on_a_stuck_line("never mind")
    desk.app.on_stop_recording_clipboard()
    desk.until(lambda: "finalizing session" in LOG.read_text(encoding="utf-8"),
               "the live session is never asked for its text")
    desk.live.sessions[-1].answers.put({"tokens": PART, "finished": True})
    desk.live.stuck = False
    desk.settle()
    same(desk.window.got, [("pasted", "before the jam never mind")],
         "what arrived in the window")


def live_trouble(connecting):
    """A live dictation that is still connecting, or whose line is stuck."""
    desk = Desk(live_engine=True)
    if connecting:
        desk.live.held = threading.Event()
        desk.press(desk.app.on_start_recording)
        desk.say("up to this word", click=False)
        desk.until(lambda: desk.live.asked, "the start asks for no live connection")
    else:
        desk.record("before the jam ", click=False)
        desk.say_on_a_stuck_line("up to this word", click=False)
    return desk


def live_cancel(connecting):
    desk = live_trouble(connecting)
    desk.press(desk.app.on_cancel_recording)
    if connecting:
        desk.live.held.set()
    desk.settle()
    desk.live.stuck, desk.live.held = False, None
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "next words#")], "what arrived in the window")


def case_live_cancel_while_connecting():
    live_cancel(connecting=True)


def case_live_cancel_on_a_stuck_line():
    live_cancel(connecting=False)


def live_pause(connecting):
    """The first pause ends the live session, and the text comes from the file (D-034)."""
    desk = live_trouble(connecting)
    desk.press(desk.app.on_pause_recording)
    if connecting:
        desk.live.held.set()
    desk.until(lambda: not desk.live.left_open(), "the live session outlives the pause")
    desk.press(desk.app.on_pause_recording)
    desk.say(" and after it")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.live.asked, 1, "live connections asked for")
    same(desk.window.got, [("pasted", ("" if connecting else "before the jam ")
                            + "up to this word and after it")], "what arrived in the window")


def case_live_pause_while_connecting():
    live_pause(connecting=True)


def case_live_pause_on_a_stuck_line():
    live_pause(connecting=False)


def case_live_exit_on_a_stuck_line():
    desk = live_trouble(connecting=False)
    desk.say(" and out")
    desk.press(desk.app.on_exit_program)
    desk.until(lambda: not desk.live.left_open(), "the live session outlives the exit")
    same(offered_for_retry(), ["before the jam up to this word and out"],
         "what the next start offers for a retry")


def select_while_recording(picks, heard_by):
    """Dictate once per way to stop, on the engine picks[0], and press the keys of the other
    picks while the recording runs. `heard_by` names who has to transcribe all of it."""
    desk = Desk(live_engine=True)
    app = desk.app
    app._ptt_insert = "clipboard"
    texts = []
    for end, stop, arrives in (
            # first, because inserted_again() needs the send key, which rests after a stop
            ("first words", app.on_stop_recording_no_insert, lambda t: []),
            ("second words", app.on_stop_recording_send, lambda t: [("pasted", t), "Enter"]),
            ("third words", app.on_stop_recording_keyboard, lambda t: [("typed", t)]),
            ("fourth words", app.on_stop_recording_clipboard, lambda t: [("pasted", t)]),
            ("the last words", desk.release_push_to_talk, lambda t: [("pasted", t)])):
        desk.select(picks[0])
        before = len(desk.window.got)
        if stop == desk.release_push_to_talk:
            desk.push_to_talk()
            desk.until(lambda: app.audio_recorder.is_recording, "push-to-talk does nothing")
        else:
            app.on_start_recording()
        desk.say("before the key ", click=False)
        for api in picks[1:]:
            desk.select(api)
        clicks = stop != desk.release_push_to_talk
        desk.say(end, clicks)
        desk.press(stop)
        desk.settle()
        text = "before the key " + end
        texts.append(text)
        whole = text + ("#" if heard_by == "live" and clicks else "")
        same(desk.window.got[before:], arrives(whole), f"what arrived after {stop.__name__}")
        if stop == app.on_stop_recording_no_insert:
            same(desk.inserted_again(), [("pasted", whole), "Enter"], "inserted later")
    same({"file": desk.file.transcribed, "groq": desk.groq.transcribed},
         {"file": [], "groq": [], **({} if heard_by == "live" else {heard_by: texts})},
         "who transcribed what")
    same(len(desk.live.sessions), len(texts) if picks[0] == "soniox-live" else 0,
         "live sessions")
    same("came back empty" in LOG.read_text(encoding="utf-8"), False,
         "the console calls a chosen file run a failed live session")
    same([heard_in(p) for p in desk.files("voice_*.mp3")], texts, "the archived audio")
    same([p.name for kind in ("*.partial", "*.needsretry") for p in desk.files(kind)], [],
         "files left behind by dictations that are over")


def case_engine_key_from_live_to_a_file_engine_while_recording():
    select_while_recording(["soniox-live", "groq"], heard_by="groq")


def case_engine_key_from_a_file_engine_to_live_while_recording():
    select_while_recording(["groq", "soniox-live"], heard_by="file")    # Soniox's file engine


def case_engine_key_from_one_file_engine_to_another_while_recording():
    select_while_recording(["elevenlabs", "groq"], heard_by="groq")


def case_engine_key_away_from_live_and_back_while_recording():
    select_while_recording(["soniox-live", "groq", "soniox-live"], heard_by="live")


def case_engine_key_of_the_active_live_engine_while_recording():
    select_while_recording(["soniox-live", "soniox-live"], heard_by="live")


def case_the_next_engine_key_counts_for_the_running_recording_too():
    desk = Desk(live_engine=True)
    desk.record("live words")
    desk.app.on_switch_api()
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")
    same(TONES, [], "tones for a switch that worked")


def engine_key_in_live_trouble(connecting):
    desk = live_trouble(connecting)
    desk.select("groq")
    desk.press(desk.app.on_stop_recording_clipboard)
    if connecting:
        desk.live.held.set()
    desk.settle()
    text = ("" if connecting else "before the jam ") + "up to this word"
    # said without a click, so the cut takes the end of the last word
    same([len(desk.window.got), text.startswith(desk.window.got[0][1])], [1, True],
         f"one text, from the file; arrived: {desk.window.got}")
    same((len(desk.groq.transcribed), desk.file.transcribed), (1, []), "transcribed by")


def case_engine_key_while_live_is_connecting():
    engine_key_in_live_trouble(connecting=True)


def case_engine_key_on_a_stuck_live_line():
    engine_key_in_live_trouble(connecting=False)


def case_engine_key_without_a_key_while_recording():
    """The console alone would not do: whoever dictates into another window must hear it."""
    for first, wanted, missing, arrives in (
            ("soniox-live", "groq", "GROQ_API_KEY", "before the key and after it#"),
            ("elevenlabs", "soniox-live", "SONIOX_API_KEY", "before the key and after it")):
        TONES.clear()
        desk = Desk(live_engine=first == "soniox-live", no_key=[missing])
        desk.record("before the key ", click=False)
        desk.select(wanted)
        same(desk.app.current_api, first, "the engine after the key press")
        desk.until(lambda: TONES, "the engine was not selected, and no tone says so")
        desk.say("and after it")
        desk.app.on_stop_recording_clipboard()
        desk.settle()
        same(desk.window.got, [("pasted", arrives)], "what arrived in the window")
        same((len(TONES), desk.groq.transcribed), (1, []), "tones, and texts from Groq")


def case_engine_key_while_a_dictation_is_transcribed():
    desk = Desk()
    desk.select("groq")
    answer = desk.groq.held["first words"] = threading.Event()
    desk.dictate("first words", desk.app.on_stop_recording_clipboard)
    desk.select("elevenlabs")
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    answer.set()
    desk.settle()
    same(desk.window.got, [("pasted", "first words"), ("pasted", "next words")],
         "what arrived in the window")
    same((desk.groq.transcribed, desk.file.transcribed), (["first words"], ["next words"]),
         "who transcribed what")


def case_engine_key_in_a_pause():
    desk = Desk(live_engine=True)
    for wanted in ("groq", "soniox-live"):
        desk.record("before the key ", click=False)
        desk.press(desk.app.on_pause_recording)
        desk.select(wanted)
        desk.press(desk.app.on_pause_recording)
        desk.say("and after it")
        desk.app.on_stop_recording_clipboard()
        desk.settle()
    same(desk.window.got, [("pasted", "before the key and after it")] * 2, "what arrived")
    same((len(desk.groq.transcribed), len(desk.file.transcribed), len(desk.live.sessions)),
         (1, 1, 1), "texts from Groq and from Soniox's file engine, and live sessions")


def case_cancel_after_an_engine_key():
    desk = Desk(live_engine=True)
    desk.record("never mind")
    desk.select("groq")
    desk.press(desk.app.on_cancel_recording)
    desk.settle()
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "next words")], "what arrived in the window")
    same(desk.groq.transcribed, ["next words"], "transcribed by the selected engine")


def case_exit_after_an_engine_key_while_recording():
    desk = Desk(live_engine=True)
    desk.record("almost gone")
    desk.select("groq")
    desk.press(desk.app.on_exit_program)
    desk.until(lambda: not desk.live.left_open(), "the live session outlives the exit")
    same(desk.window.got, [], "an exit inserts nothing")
    same([p.name for p in desk.files("*.partial")], [], "crash files left behind")
    same(offered_for_retry(), ["almost gone"], "what the next start offers for a retry")


def case_a_lost_microphone_after_an_engine_key():
    desk = Desk(live_engine=True)
    desk.record("up to this word", click=False)
    desk.select("groq")
    desk.mic.unplug(comes_back=False)
    check_recording_so_far(desk, "up to this word")
    same(desk.groq.transcribed, ["up to this word"], "transcribed by the selected engine")


def case_an_engine_selected_while_recording_that_then_fails():
    """The live text is given up for the selected engine's, so its failure must cost nothing."""
    desk = Desk(live_engine=True)
    desk.groq.down = True
    desk.record("lost words")
    desk.select("groq")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [], "what arrived in the window")
    same(offered_for_retry(), ["lost words"], "what the next start offers for a retry")
    desk.select("elevenlabs")
    desk.app.on_retry_last_failed()
    desk.settle()
    same(desk.window.got, [("pasted", "lost words")], "what arrived after the retry")


def case_each_engine_key_selects_its_engine():
    desk = Desk()
    app = desk.app

    def remembered():
        return tb.engine_memory.read_last_engine(app._state_path, config.AVAILABLE_APIS)

    same(remembered(), None, "the engine remembered by a start")
    desk.select("elevenlabs")                   # active already, but now it is a choice
    same(remembered(), "elevenlabs", "remembered after the key of the active engine")
    for first in config.AVAILABLE_APIS:
        for wanted in config.AVAILABLE_APIS:
            desk.select(first)
            active, desk.built = app.transcriber, []
            desk.select(wanted)
            same((app.current_api, remembered()), (wanted, wanted), f"from {first}")
            same(desk.built, [] if wanted == first else [wanted], f"built, from {first}")
            same(app.transcriber is active, wanted == first or
                 {first, wanted} in ({"groq", "groq-large"}, {"elevenlabs", "soniox"}),
                 f"the engine object is the one from before, from {first} to {wanted}")
    same(TONES, [], "tones for selections that worked")

    desk.select("elevenlabs")
    desk.no_key.add("SONIOX_API_KEY")
    panel = tb.console_ui.render_switch_failed = mock.Mock(
        wraps=tb.console_ui.render_switch_failed)
    for count, wanted in enumerate(("soniox", "soniox-live"), 1):
        desk.select(wanted)
        desk.until(lambda: len(TONES) == count, f"{wanted} fails, and no tone says so")
    tb.create_transcriber = mock.Mock(side_effect=ImportError("no module named groq"))
    desk.select("groq")
    desk.until(lambda: len(TONES) == 3, "the engine cannot be built, and no tone says so")
    same((app.current_api, remembered(), app.transcriber is desk.file),
         ("elevenlabs", "elevenlabs", True), "the engine after three failed selections")
    same([(call.kwargs["wanted"], call.args[4]) for call in panel.call_args_list],
         [(config.API_DISPLAY[api]["label"], missing) for api, missing in (
             ("soniox", ["SONIOX_API_KEY"]), ("soniox-live", ["SONIOX_API_KEY"]),
             ("groq", []))], "the engine and the missing key the console names")

    tb.create_transcriber = desk.build
    app.on_switch_api()
    same((app.current_api, len(TONES)), ("groq-large", 3),
         "Ctrl+Alt+L skips the engines without a key, and makes no sound")


def case_without_any_key_the_engine_keys_only_say_so():
    desk = Desk(no_key=set(config.API_KEY_ENV.values()))
    desk.select("elevenlabs")
    desk.until(lambda: TONES, "no engine can be selected, and no tone says so")
    same((desk.app.current_api, desk.app.transcriber), (None, None), "the engine selected")


def case_live_rejected_key():
    desk = Desk(live_engine=True)
    desk.live.rejects_the_key = True
    desk.dictate("live words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "live words")], "what arrived in the window")
    same(LOG.read_text(encoding="utf-8").count("[AUTH]"), 1, "lines that name the rejected key")


def case_live_reads_without_audio_send_nothing_twice():
    desk = Desk(live_engine=True)
    desk.record("before the gap", click=False)
    desk.mic.unplug(comes_back=True)
    desk.until(lambda: desk.mic.plugged, "the app never opens the microphone again")
    desk.say(" and after it")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    sent = [chunk for chunk in desk.live.sessions[-1].audio if any(chunk)]
    spoken = speech("before the gap", click=False) + speech(" and after it")
    assert sent == spoken, f"Soniox Live got {len(sent)} chunks of {len(spoken)} recorded ones"


def case_live_self_test_twice_during_a_recording():
    desk = Desk(live_engine=True)
    # not at the app's own rate, like the shipped file: its rate has to be announced (#12)
    sf.write(str(DISK / "test_audio.wav"),
             np.frombuffer(b"".join(speech("self test ok")), "<i2").repeat(2), 2 * ah.RATE)
    desk.record("before the test ", click=False)
    for _ in range(2):
        desk.app.handle_test_transcription()
    desk.say("and after it")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same([text for _, text in desk.window.got],
         ["self test ok#", "self test ok#", "before the test and after it#"],
         "what arrived in the window")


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
    desk.until(lambda: TONES, "the recording ended, and no tone says so")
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


def case_a_start_without_any_data_alarms_and_says_what_to_do():
    desk = Desk()
    ah.AUDIO_STALL_TIMEOUT_SECONDS = 0.5
    desk.app.on_start_recording()
    desk.until(lambda: TONES, "the recording ended, and no tone says so")
    desk.until(lambda: "Start again in a few seconds" in LOG.read_text(encoding="utf-8"),
               "nothing says what to do")
    same([p.name for p in desk.files("*.partial")], [], "crash files left behind")


def case_a_silent_microphone_alarms_once_and_goes_on_recording():
    desk = Desk()
    ah.SILENT_MIC_CHUNKS = 20
    desk.mic.said.extend(speech("") * 2)
    desk.app.on_start_recording()
    desk.until(lambda: TONES, "ten silent seconds, and no tone says so")
    desk.say("and yet it works")
    desk.app.on_stop_recording_clipboard()
    desk.settle()
    same(desk.window.got, [("pasted", "and yet it works")], "what arrived in the window")

    TONES.clear()
    desk.mic.said.extend(speech("") * 2)
    desk.app.on_start_recording()
    desk.until(lambda: TONES, "the next recording is silent too, and no tone says so")
    desk.mic.unplug(comes_back=False)
    desk.until(lambda: desk.files("*.needsretry"), "the lost recording is never saved")
    desk.settle()
    same(len(TONES), 1, "alarms in a silent recording that then lost its microphone")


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


def case_no_engine_writes_the_text_to_the_log():
    """The real file engines behind a faked network, each once for a dictation and once for
    the self-test. Groq comes first with an end for each of its filters to cut off."""
    ends = iter((" Vielen Dank.", " und", "", "", "", "", "", ""))
    text = "Der rote Elefant tanzt im dunklen Garten"
    SAID.append(text)

    def answer(request):
        path = request.url.path
        if request.method == "POST" and not path.endswith(("/files", "/transcriptions")) \
                or path.endswith(("/audio/transcriptions", "/transcript")):
            answered = f"Ähm, {text}.{next(ends)}"
            if "groq" in request.url.host:
                return httpx.Response(200, text=answered)
            return httpx.Response(200, json={"text": answered, "transcription_id": "t1"})
        return httpx.Response(200, json={"id": "i1", "status": "completed"})

    class Client(httpx.Client):
        def __init__(self, **kw):
            super().__init__(transport=httpx.MockTransport(answer), **kw)

    desk = Desk()
    sf.write(str(DISK / "test_audio.wav"), np.zeros(ah.RATE), ah.RATE)
    with mock.patch.multiple(tr, GROQ_API_KEY="k", ELEVENLABS_API_KEY="k"), \
            mock.patch.object(httpx, "Client", Client):
        engines = [tr.GroqTranscriber(), tr.SonioxAsyncTranscriber(), tr.ElevenLabsTranscriber()]
        engines[0].client = groq.Groq(api_key="k", http_client=Client())
        for engine in engines[:1] + engines:
            desk.app.transcriber = engine
            desk.dictate("abcdefghijklm", desk.app.on_stop_recording_clipboard)
            desk.settle()
            desk.app.handle_test_transcription()
            desk.settle()
    same([arrived.rstrip(".") for _, arrived in desk.window.got], [text] * 8,
         "what arrived in the window")


def case_an_unwritable_log_disturbs_no_dictation():
    desk = Desk()
    sys.stderr = tb.StreamToLogger(tb._stdio_logger, logging.INFO)     # as the app runs
    with tb.file_handler.lock:
        tb.file_handler.stream.close()
        tb.file_handler.stream = None
        LOG.unlink()
        LOG.mkdir()                             # nothing can be written there
    desk.dictate("first words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    LOG.rmdir()
    desk.dictate("next words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "first words"), ("pasted", "next words")],
         "what arrived in the window")
    same(LOG.read_text(encoding="utf-8").count(" inserted via clipboard"), 1,
         "logged inserts, once the log can be written again")


def case_a_log_that_cannot_be_rotated_loses_no_line():
    desk = Desk()
    sys.stderr = tb.StreamToLogger(tb._stdio_logger, logging.INFO)     # as the app runs
    tb.file_handler.maxBytes = 1                # every line wants to rotate
    tb.file_handler.rotator = mock.Mock(side_effect=PermissionError("held by another program"))
    desk.dictate("first words", desk.app.on_stop_recording_clipboard)
    desk.settle()
    same(desk.window.got, [("pasted", "first words")], "what arrived in the window")
    log = LOG.read_text(encoding="utf-8")
    for line in ("application starting", "Recording started", "Archived as", "Text archived",
                 "Text for sequence 0 inserted via clipboard"):
        assert line in log, f"{line!r} is missing in the log"
    tb.file_handler.rotator = None
    tb.logger.info("rotates again")
    same(LOG.read_text(encoding="utf-8").count("\n"), 1, "lines in the log after its rotation")


CASES = {name.removeprefix("case_"): case for name, case in list(globals().items())
         if name.startswith("case_")}
PENDING = {}    # case -> why it fails, and what it says when it fails for that reason


# ---- running them --------------------------------------------------------------------
def run_here(name):
    """Run one case in this process and end it, whatever threads the app still has."""
    threading.excepthook = lambda died: traceback.print_exception(
        died.exc_value, file=sys.stdout)        # stderr also holds the app's console
    failed = True
    try:
        CASES[name]()
        same(in_the_log(), set(), "dictated or copied text in the log")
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
                print(f"FAIL  {name}: passes now -- take it out of PENDING")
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
