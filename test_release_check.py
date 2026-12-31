#!/usr/bin/env python3
"""The startup check for a newer release (#136, D-037), from `run()` to the console line.

    python3 test_release_check.py     # verify, exit non-zero on failure

Two promises matter here. Nothing but a version number gets from the answer to the
console or into the log, and dictation never waits for the request. So the real code runs:
`ThoughtborneApp.run()`, `release_check`, httpx, the console queue and the log file. A
server on 127.0.0.1 plays GitHub and sends raw bytes, and `App` replaces only the parts of
the tool that need Windows or a microphone. No request can leave the machine: `httpx.head`
is redirected to that server for every start, and any other host is refused before its name
is looked up, should the code ever follow a redirect.

What the cases pin:

  - Which pairs of installed and latest version bring the notice, that the notice is the
    whole output, and that nobody asks when the installed version cannot be read.
  - Forged and broken answers. Console and log are compared as a whole with what the tool
    itself writes, so any other line is a failure, wherever it came from: the app, a
    library's own logging, a warning or a traceback. One case switches a library's logging
    on to prove that this comparison would see a leak.
  - What the request carries: no version, no identifier, nothing beyond plain HTTP.
  - The switch: off means no thread and no request.
  - A server that never answers: the tool is ready, and ends, while the request hangs.
  - The second attempt: once, a minute later, and only if there was no answer at all.

`test_config_loading.py` covers how the switch is read from the settings file,
`test_console_ui.py` how the notice looks.

Not covered: the real GitHub, TLS, a proxy, and a start on Windows.
"""
import ctypes
import io
import logging
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import types
from pathlib import Path
from unittest import mock

import httpx


# ---- import the app off Windows (as in test_dictation_path.py) ---------------------
class _AnyCallable:
    def __call__(self, *a, **k):
        return 0

    def __getattr__(self, n):
        return _AnyCallable()

    def __setattr__(self, n, v):  # swallow the module-level argtypes/restype config
        pass


ctypes.windll = _AnyCallable()
ctypes.WinDLL = lambda *a, **k: _AnyCallable()
for _name in ("keyboard", "pyperclip", "pyaudio", "msvcrt"):
    sys.modules.setdefault(_name, types.ModuleType(_name))
sys.modules["pyaudio"].paInt16 = 16

import config  # noqa: E402
import console_ui  # noqa: E402
import release_check  # noqa: E402

DISK = Path(tempfile.mkdtemp(prefix="tb_release_check_"))      # removed in main()
LOG = DISK / "thoughtborne.log"
SCREEN = io.StringIO()      # all that reaches the terminal, a library's stderr included
# Under pytest the drivers share a process, and others silence the app's loggers. So this one
# loads its own copy of the app, with loggers of its own.
_loaded = sys.modules.pop("thoughtborne", None)
_shared, _own = logging.getLogger, logging.Manager(logging.RootLogger(logging.WARNING)).getLogger
with mock.patch.multiple(sys, stdout=SCREEN, stderr=SCREEN), \
        mock.patch.object(logging, "getLogger", lambda name=None: (
            _own if (name or "").startswith("Thoughtborne") else _shared)(name)), \
        mock.patch.object(config, "LOG_FILE", LOG):
    import thoughtborne as tb  # noqa: E402
    APP_STREAMS = {"stdout": sys.stdout, "stderr": sys.stderr}     # both also feed the log
if _loaded:
    sys.modules["thoughtborne"] = _loaded

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "*"
PATIENCE = 20       # seconds until a wait counts as failed; no green run gets near it


# ---- the stand-ins -----------------------------------------------------------------
SILENT = None


class Server:
    """GitHub on 127.0.0.1: one of `answers` per request, the last one from then on.
    SILENT keeps the request waiting until `hang_up` is set. The port stays taken until the
    process ends, or a run beside this one could get it and answer in this one's place."""

    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []
        self.reached, self.hang_up = threading.Event(), threading.Event()
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.url = "http://127.0.0.1:%d/" % self.listener.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while True:
            line, _ = self.listener.accept()
            answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
            with line:
                try:
                    self.asked.append(line.recv(65536))
                    self.reached.set()
                    if answer is SILENT:
                        self.hang_up.wait()
                    else:
                        line.sendall(answer)
                except OSError:
                    pass    # the client had read enough


class App(tb.ThoughtborneApp):
    """The app with its real run(), minus Windows, microphone and dictation."""

    def __init__(self):
        self.current_api = "groq"
        self.hotkey_manager = None
        self.in_main_loop, self.closing = threading.Event(), threading.Event()

    status_display_thread = recording_loop_thread = cleanup = lambda self: None
    _register_hotkeys = lambda self: True

    def _announce_hotkey_state(self, hotkeys_ok):
        tb.console_logger.info("READY", extra={"raw_console": True})

    @property
    def running(self):      # what the main loop asks before every round
        self.in_main_loop.set()
        self.closing.wait()
        return False


def start(server, version="1.3.0", check=True, hangs=False):
    """One start and end of the tool, with `server` in GitHub's place. `hangs`: end it while
    the request still waits. Returns the screen, the log, the calls of httpx.head, the
    waits between attempts and the threads that asked."""
    calls, waits, real_head, real_lookup = [], [], httpx.head, socket.getaddrinfo

    def head(url, **kw):
        calls.append((url, kw))
        # Without the tool's own time limit, which a busy test machine could reach.
        return real_head(server.url, **{**kw, "timeout": PATIENCE})

    def lookup(host, *args, **kw):
        if host != "127.0.0.1":
            raise OSError(f"{host} is not this machine")
        return real_lookup(host, *args, **kw)

    def join(threads):
        for thread in threads:
            thread.join(PATIENCE)
            assert not thread.is_alive(), f"{thread.name} does not end"

    SCREEN.seek(0)
    SCREEN.truncate()
    log_before = LOG.stat().st_size if LOG.exists() else 0
    app = App()
    with mock.patch.multiple(sys, **APP_STREAMS), \
            mock.patch.object(httpx, "head", head), \
            mock.patch.object(socket, "getaddrinfo", lookup), \
            mock.patch.multiple(
                tb, VERSION=version, UPDATE_CHECK_ENABLED=check, ARCHIVE_FOLDER=DISK,
                time=types.SimpleNamespace(sleep=waits.append),
                recover_salvaged_recordings=lambda: [], recover_partial_files=lambda: []):
        main_thread = threading.Thread(target=app.run, name="run()", daemon=True)
        main_thread.start()
        assert app.in_main_loop.wait(PATIENCE), "the main loop is never reached"
        asking = [t for t in threading.enumerate() if t.name == "ReleaseCheck"]
        if not hangs:
            join(asking)
        elif asking:
            assert server.reached.wait(PATIENCE), "the request never arrived"
        app.closing.set()
        join([main_thread])
        if hangs:
            assert all(t.is_alive() for t in asking), "the request was not waiting any more"
            server.hang_up.set()
            join(asking)
        tb._console_log_queue.join()
    log = LOG.read_text(encoding="utf-8")[log_before:] if LOG.exists() else ""
    own_line = re.compile(r"\S+ \S+ - DEBUG - \[ReleaseCheck\] \w+ - (.*)")
    return types.SimpleNamespace(
        screen=SCREEN.getvalue(), calls=calls, waits=waits, asking=asking,
        log=[m[1] if (m := own_line.fullmatch(line)) else line for line in log.splitlines()])


# ---- what the tool may write -------------------------------------------------------
QUIET = "READY\n"
NO_RELEASE = "Release check: the answer names no release"


def notice(latest, installed):
    return QUIET + "\n".join(["", *console_ui.render_update_notice(
        latest, installed, release_check.LATEST_URL, ansi=False)]) + "\n"


def found(latest, *more):
    return [f"Release check: the latest release is {latest}", *more]


NOTICE_LOGGED = "Status block: event=new-release api=groq"


def is_quiet(run):
    """Whether this start wrote nothing but that it got no usable answer."""
    return run.screen == QUIET and (
        run.log == [NO_RELEASE]
        or len(run.log) == 2 and all(
            re.fullmatch(r"Release check: no answer \([A-Za-z]+\)", line) for line in run.log))


# ---- answers -----------------------------------------------------------------------
TAGS = "https://github.com/timwessels/thoughtborne-windows/releases/tag/"
MARK = "SMUGGLED"


def redirect(location, more="", reason="Found", status=302):
    return (f"HTTP/1.1 {status} {reason}\r\nLocation: {location}\r\n{more}"
            "Content-Length: 0\r\n\r\n").encode()


HOSTILE = {
    # an address that is not a release of this repository
    "another host": redirect(f"https://{MARK}.example/timwessels/thoughtborne-windows"
                             "/releases/tag/v9.9.9"),
    "host behind a user name": redirect(TAGS.replace("github.com", f"github.com@{MARK}.example")
                                        + "v9.9.9"),
    "a host like github.com": redirect(TAGS.replace("github.com", "githubXcom") + "v9.9.9"),
    "no TLS": redirect(TAGS.replace("https", "http") + "v9.9.9"),
    "another repository": redirect(TAGS.replace("timwessels", MARK) + "v9.9.9"),
    "a relative address": redirect("/timwessels/thoughtborne-windows/releases/tag/v9.9.9"),
    "a broken address": redirect(f"https://[{MARK}"),
    "a broken port": redirect(f"https://github.com:{MARK}/x"),
    # something beside the number
    "text after it": redirect(TAGS + f"v9.9.9 {MARK}"),
    "text before the address": redirect(f"{MARK} {TAGS}v9.9.9"),
    "a query": redirect(TAGS + f"v9.9.9?{MARK}"),
    "a colour code": redirect(TAGS + f"v9.9.9\x1b[31m{MARK}"),
    "a NUL": redirect(TAGS + "v9.9.9\0"),
    "a bare line feed": redirect(TAGS + f"v9.9.9\n{MARK}"),
    "a folded line": redirect(TAGS + f"v9.9.9\r\n {MARK}"),
    "a second address": redirect(TAGS + "v9.9.9", f"Location: {MARK}\r\n"),
    "a release candidate": redirect(TAGS + "v9.9.9-rc1"),
    # not a number as we write it
    "other digits": redirect(TAGS + "v٩.٩.٩"),
    "five digits": redirect(TAGS + "v99999.0.0"),
    "five digits in the middle": redirect(TAGS + "v9.99999.0"),
    "five digits at the end": redirect(TAGS + "v9.9.99999"),
    "a very long number": redirect(TAGS + "v9.9." + "9" * 5000),
    # other parts of the answer
    "the reason phrase": redirect("/", reason=MARK),
    "a rate limit": redirect("/", f"Retry-After: {MARK}\r\n", MARK, 429),
    "a cookie": redirect("/", f"Set-Cookie: {MARK}={MARK}\r\n"),
    "a cookie that http.cookiejar trips over":
        redirect("/", f"Set-Cookie: a=b; expires=Wed, 09 Feb {'7' * 5000} 22:23:32 GMT\r\n"),
    "a login page": f"HTTP/1.1 200 OK\r\nContent-Length: 8\r\n\r\n{MARK}".encode(),
    # no HTTP at all
    "garbage": MARK.encode() * 50 + b"\r\n\r\n",
    "a broken header": f"HTTP/1.1 302 Found\r\n{MARK} \x01\r\n\r\n".encode(),
    "an oversized header": f"HTTP/1.1 302 Found\r\nX: {MARK * 40000}\r\n\r\n".encode(),
    "a dropped connection": b"",
}


# ---- cases -------------------------------------------------------------------------
def test_which_versions_bring_the_notice():
    for installed, latest, shown in (
            ("1.2.0", "1.3.0", "1.2.0"),
            ("1.3.0", "1.3.0", None),
            ("1.4.0", "1.3.0", None),
            ("1.9.0", "1.10.0", "1.9.0"),               # compared as numbers
            ("1.4.0rc1", "1.4.0", "1.4.0rc1"),
            ("1.4.0-rc1", "1.4.0", "1.4.0-rc1"),        # the older spelling
            ("1.4.0rc1", "1.3.0", None),
            ("1.3.0+dev.50854a6", "1.3.0", None),       # D-021
            ("1.3.0+dev.50854a6", "1.4.0", "1.3.0"),
            ("1.4.0rc1+dev.50854a6", "1.4.0", "1.4.0rc1")):
        server = Server(redirect(f"{TAGS}v{latest}"))
        run = start(server, installed)
        what = f"{installed} installed, {latest} released"
        assert run.screen == (notice(latest, shown) if shown else QUIET), (what, run.screen)
        assert run.log == found(latest, *[NOTICE_LOGGED] * bool(shown)), (what, run.log)
        assert len(server.asked) == 1 and run.waits == [0], (what, len(server.asked), run.waits)


def test_the_number_is_rebuilt():
    run = start(Server(redirect(TAGS + "v0001.0040.0")))
    assert run.screen == notice("1.40.0", "1.3.0"), run.screen


def test_an_unreadable_installed_version_asks_nobody():
    for version in (None, "", "1.3", "1.3.0.1", "1.3.0beta", "1.3.0\n", "٣.0.0"):
        server = Server(redirect(TAGS + "v9.9.9"))
        run = start(server, version)
        assert (run.screen, run.log, run.calls, server.asked) == (QUIET, [], [], []), version


def test_nothing_but_a_number_gets_out_of_an_answer():
    for what, answer in HOSTILE.items():
        server = Server(answer)
        run = start(server)
        assert is_quiet(run), (what, run.screen[:600], run.log[:6])
        # an answer ends the check, no answer is followed by the one second attempt
        assert len(server.asked) == len(run.log), (what, len(server.asked), run.log)


def test_a_leak_would_be_seen():
    """httpx's own log line quotes the answer. Switched on, it has to show up in both."""
    httpx_log, handler = logging.getLogger("httpx"), logging.StreamHandler(APP_STREAMS["stderr"])
    httpx_log.addHandler(handler)
    httpx_log.setLevel(logging.INFO)
    try:
        run = start(Server(HOSTILE["the reason phrase"]))
    finally:
        httpx_log.setLevel(logging.NOTSET)
        httpx_log.removeHandler(handler)
    assert MARK in run.screen and MARK in "\n".join(run.log) and not is_quiet(run), run


def test_the_request_says_nothing_about_the_user():
    server = Server(redirect(TAGS + "v1.4.0"))
    (url, options), = start(server).calls
    assert url == release_check.LATEST_URL == TAGS.replace("tag/", "latest"), url
    assert 0 < options["timeout"] <= 5, options
    request, *headers = server.asked[0].decode("ascii").rstrip("\r\n").split("\r\n")
    assert request == "HEAD / HTTP/1.1", request
    headers = dict(line.split(": ", 1) for line in headers)
    assert headers.pop("User-Agent") == "Thoughtborne", headers
    assert set(headers) == {"Host", "Accept", "Accept-Encoding", "Connection"}, headers


def test_switched_off_there_is_no_request():
    # A silent server: a thread that asked it could not have ended unnoticed.
    on, off = Server(SILENT), Server(SILENT)
    run = start(on, hangs=True)
    assert len(run.asking) == 1 and on.asked, run
    run = start(off, check=False, hangs=True)
    assert (run.asking, run.calls, off.asked) == ([], [], []), run
    assert (run.screen, run.log) == (QUIET, []), run


def test_nothing_waits_for_a_server_that_never_answers():
    # start() has seen the main loop reached and run() over while the request hung.
    run = start(Server(SILENT), hangs=True)
    assert [t.daemon for t in run.asking] == [True], "the thread would outlive the tool"
    assert is_quiet(run), run


def test_one_more_attempt_if_there_was_no_answer():
    server = Server(b"", redirect(TAGS + "v1.4.0"))
    run = start(server)
    assert run.screen == notice("1.4.0", "1.3.0"), run.screen
    assert run.log == ["Release check: no answer (RemoteProtocolError)",
                       *found("1.4.0", NOTICE_LOGGED)], run.log
    assert run.waits == [0, tb.RELEASE_CHECK_RETRY_S] == [0, 60], run.waits

    with socket.socket() as deaf:       # taken, but nobody listens: refuses the connection
        deaf.bind(("127.0.0.1", 0))
        run = start(types.SimpleNamespace(url="http://127.0.0.1:%d/" % deaf.getsockname()[1]))
    assert run.log == ["Release check: no answer (ConnectError)"] * 2 and is_quiet(run), run

    server = Server(redirect("/"), redirect(TAGS + "v1.4.0"))      # an answer is an answer
    run = start(server)
    assert run.log == [NO_RELEASE] and is_quiet(run) and len(server.asked) == 1, run


CASES = [
    test_which_versions_bring_the_notice,
    test_the_number_is_rebuilt,
    test_an_unreadable_installed_version_asks_nobody,
    test_nothing_but_a_number_gets_out_of_an_answer,
    test_a_leak_would_be_seen,
    test_the_request_says_nothing_about_the_user,
    test_switched_off_there_is_no_request,
    test_nothing_waits_for_a_server_that_never_answers,
    test_one_more_attempt_if_there_was_no_answer,
]


def main():
    failures = 0
    try:
        for case in CASES:
            try:
                case()
                print(f"PASS  {case.__name__}")
            except Exception as e:  # a crash is also a failure
                failures += 1
                print(f"FAIL  {case.__name__}: {type(e).__name__}: {e}")
        if failures:
            print(f"\nFAIL: {failures}/{len(CASES)} case(s) failed")
            return 1
        print(f"\nOK: all {len(CASES)} release-check cases pass "
              f"({len(HOSTILE)} forged or broken answers)")
        return 0
    finally:
        shutil.rmtree(DISK, ignore_errors=True)


def test_all():
    """The pytest entry point (#242): the whole driver as one collected test."""
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
