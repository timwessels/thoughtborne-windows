"""
Graphical settings + first-run onboarding app for Thoughtborne (#144).

One tkinter window that doubles as the first-run wizard (rail: Back / Next /
"Save & restart") and the everyday settings dialog (rail: "Save & restart" /
Cancel) -- every save restarts the tool, keyed or keyless (#271, D-014). The two
modes differ by the `--first-run` CLI flag, or an auto-promote to the wizard when no
API key is stored yet (#163); the tabs (Overview -> Provider -> Hotkeys -> Behavior
-> Machine room -> How you dictate) are identical in both ("one window, one face").
German or English, switchable in the header.

Pure stdlib: tkinter + ctypes + threading + queue + subprocess + webbrowser. This
module holds NO IO or validation logic of its own -- every file read/write, key
check, hotkey decode/validate/collision check, and preset is a call into the CP1
modules (`settings_io`, `key_check`, `config`, `settings_strings`) plus
`engine_memory` for the #193 last-engine state file and `settings_theme` for the
#155 visual design (all stdlib-only, so the tool spawns the app on its own venv
interpreter and the off-Windows tests load these modules directly). The app no longer
pins the native `vista` ttk theme: `settings_theme`
pins `clam` plus an explicit style module as the first step of `__init__`, so the
window's white surfaces, card sections and type ladder are what this code
specifies rather than what the OS draws (D-010). Tk is not thread-safe, so the "Test key"
round-trip runs on a daemon worker and marshals its result back through a
`queue.Queue` polled by `root.after` -- widgets are only ever touched on the UI
thread.

Every Windows-only call (High-DPI awareness, launching wt.exe / Thoughtborne.bat,
opening the install folder in Explorer) lives inside a function behind try/except, so
importing this module can never hard-crash at load. It is not unit-tested (a display +
real Windows are needed -- the render, the Tk state-bit capture, and the live key check
are hands-on, #151); it must `py_compile` cleanly.

Known capture limits, mirrored from state-144 / the #151 hands-on list (not shown
in the UI): Win-modifier combos cannot be captured (no Tk state bit -- hand-edit
path only), and `TK_STATE_ALT` (0x20000) plus the keycode-is-the-VK contract of
the #325 capture decode rest on real-Windows behavior the off-Windows ladder
cannot prove. AltGr captures as the Ctrl+Alt combo it is since #325. A combo the
RUNNING tool holds itself is capturable since #335: while a capture arms, the app
asks the tool through the `restart_signal` suspend handshake to release its global
hotkeys and arms only on the tool's ACK. A combo held system-wide by ANOTHER
application still never reaches the widget -- Windows delivers that keypress to its
owner.
"""

import argparse
import copy
import os
import queue
import subprocess
import sys
import threading
import time
import webbrowser

# Startup-timing instrumentation (#195): stamp the earliest in-process moment -- in
# both clocks -- and read the tool's cross-process spawn stamp BEFORE the heavy imports
# below, so the breakdown written at first paint can tell the pythonw/venv cold start
# (the previously unmeasured part: OS process creation + interpreter/venv start up to
# this first Python line) apart from imports and tkinter construction. Two clocks
# because they answer different questions: perf_counter (_T_MODTOP) drives the local
# phase deltas; a wall clock (_WALL_ENTRY via time.time) is comparable across processes,
# so _WALL_ENTRY - _SPAWN_TS is the spawn->entry cold start and time.time() - _SPAWN_TS
# at first map is the spawn->visible total. All best-effort -- a missing/garbled spawn
# stamp just drops the cross-process deltas.
_T_MODTOP = time.perf_counter()
_WALL_ENTRY = time.time()
try:
    _SPAWN_TS = float(os.environ.get("THOUGHTBORNE_SPAWN_TS", ""))
except (TypeError, ValueError):
    _SPAWN_TS = None

import tkinter as tk
from tkinter import ttk, messagebox

import config
import console_ui
import engine_memory
import key_check
import restart_signal
import settings_instance
import settings_io
import settings_strings as strings
import settings_theme
import settings_visibility
from hotkey_parse import format_combo, parse_hotkey_lexical
from key_check import KeyStatus

_T_IMPORTS = time.perf_counter()

# ---- colours: one palette, defined in settings_theme (#155, D-010). The status
# colours (glyph + colour + text together; red stays for the rejected key) plus
# the two surfaces the non-ttk widgets (tk.Label links, key chips) sit on. ----
from settings_theme import (LINK_COLOR, TEXT_COLOR, GREEN, RED, GREY, AMBER,
                            PAGE, CARD, ACCENT, MUTED)

# CreateProcess flag exists only on Windows; 0 is a harmless no-op elsewhere so a
# stray import off-Windows can't fail at module load.
CREATE_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

_TAB_KEYS = ("welcome.tab", "provider.tab", "hotkeys.tab", "behavior.tab",
             "machine.tab", "done.tab")

# The key fields, in card order (#343): provider -> (the .env var its field manages,
# its live key check). The one place a provider's key is wired: the fields, the
# load-time snapshot, the save's live half and the Test buttons all read it. Its .env
# names must be exactly settings_io.ENV_KEYS, in order -- a managed key without a
# field here reads as cleared, and every save would delete it from .env
# (test_settings_io pins the two together).
_PROVIDERS = {
    "groq":       ("GROQ_API_KEY", key_check.check_groq_key),
    "soniox":     ("SONIOX_API_KEY", key_check.check_soniox_key),
    "elevenlabs": ("ELEVENLABS_API_KEY", key_check.check_elevenlabs_key),
}

# How many callback-exception blocks one settings process writes before it goes quiet
# (#240). A callback that throws once usually throws again -- a failing `after` loop
# would append a block per tick, and these appends bypass the tool's log rotation
# (only the tool's own writes rotate it). Twenty blocks are plenty for any diagnosis.
_ERROR_LOG_CAP = 20

# Pixel gear for the masthead (#228): 15x15, six teeth, open
# hub; the gear cites the settings hotkey's own mnemonic ("G as in gear", #164).
# Generated by supersampling a clean vector gear (ring + 6 trapezoid teeth +
# round hub) down onto the grid, so it is exactly symmetric; "#" is a fully lit
# pixel, "+" a half-lit one -- the anti-aliased edge that keeps the shape
# readable at this size. Rendered by SettingsApp._pixel_canvas. Art, not
# prose -- edit like console_ui's logo marks, never "reformat".
_GEAR_PIXELS = (
    "......###......",
    ".....+###+.....",
    "..+..+###+..+..",
    ".###+#####+###.",
    "+#############+",
    "+####+...+####+",
    "..###.....###..",
    "..+##.....##+..",
    "..###.....###..",
    "+####+...+####+",
    "+#############+",
    ".###+#####+###.",
    "..+..+###+..+..",
    ".....+###+.....",
    "......###......",
)


def _enable_high_dpi() -> None:
    """Make the app system-DPI aware BEFORE tk.Tk() so text is crisp at 150/200 %
    (plan D1). SetProcessDpiAwareness(1) is SYSTEM DPI aware -- the stable baseline;
    per-monitor-v2 (value 2, crisp when dragged across mixed-DPI monitors) is a noted
    optional upgrade, deliberately not taken here. Prefer the modern shcore call,
    fall back to the legacy user32 one (also system aware); all guarded so a non-
    Windows or old system just runs unscaled."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


_APP_ICON = config.SCRIPT_DIR / "assets" / "logo" / "thoughtborne.ico"


def _set_window_icon(root) -> None:
    """Give the window the app icon (D-016): title bar, taskbar button, Alt+Tab.

    Two calls, deliberately (#296): they write to different places and reach different
    consumers. `default=` sets the *class* icon -- the process-wide one any window that
    carries none of its own falls back to, and what Tk otherwise fills with its feather;
    but on a window Tk has already mapped it rewrites that class icon and tells the
    window itself nothing, so the shell's taskbar button keeps the feather it captured
    when the window appeared. The window-specific call is the one that reaches the
    button: Tk turns it into WM_SETICON with the exact 16 and 32 px frames. So neither
    is a duplicate of the other, and `default=` stays: it is what D-016 shipped and what
    the title bar and Alt+Tab have read correctly ever since. Each call needs its own
    guard -- off Windows the `-default` form raises, and a shared one would skip the
    other.

    Call it only once the window is realized (after an update_idletasks) -- that rule is
    the `default=` path's: applied to an unrealized window it registers Tk's window class
    from the 32 px frame alone, and the title bar gets a blurred scale-down instead of
    the crisp 16 px one (verified on Tk 8.6.12, 2026-09-07). The window-specific call has
    no such precondition; it forces its own wrapper. Idempotent, so __init__ can repeat
    it from the running loop. Off-Windows every call is a silent no-op that never costs a
    launch: X11 Tk knows neither the `default=` form nor the .ico format, and the
    try/except swallows the TclError."""
    try:
        root.iconbitmap(default=str(_APP_ICON))   # the process-wide class icon
    except Exception:
        pass
    try:
        root.iconbitmap(str(_APP_ICON))           # this window: WM_SETICON (#296)
    except Exception:
        pass


def _enable_dark_title_bar(root) -> None:
    """Ask DWM to draw this window's title bar dark (#228).

    The title bar is OS-drawn -- the one surface the theme module cannot touch
    (the seam D-010 originally cited against a dark look). Windows 10 20H1+
    honours DWMWA_USE_IMMERSIVE_DARK_MODE (attribute 20; 19 on slightly older
    builds); anything else -- off-Windows, ancient builds, a fault -- is a silent
    no-op and the window simply keeps a light title bar."""
    try:
        import ctypes
        root.update_idletasks()      # realize the window so the HWND exists
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1)
        for attr in (20, 19):        # DWMWA_USE_IMMERSIVE_DARK_MODE, pre-20H2 alias
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attr, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass


def _size_window(root: tk.Tk) -> None:
    """Size the window DPI-robustly and never larger than the screen.

    A fixed physical-pixel geometry does not grow with the DPI-scaled fonts, so at
    150/200 % it both clips content and can overrun a small (1366x768) laptop. Scale
    the base dimensions by the DPI factor (winfo_fpixels('1i')/96, i.e. 1.0 at 100 %),
    then clamp to the screen less a margin for the taskbar/edges, so the window -- and
    its rail buttons -- always stay on-screen and reachable. Content still fitting
    inside the scaled window is a hands-on check (#151); the point here is to not ship
    a guaranteed clip on scaled displays. All wrapped in try/except so a display quirk
    just leaves Tk's own default size."""
    # Width floor since the sixth tab (#281): measured under Xvfb, six tab labels
    # need 824 px, and clam neither wraps nor scrolls a too-narrow strip -- it
    # squeezes every tab and clips the labels silently. So the MINIMUM carries the
    # strip (860) and the base sits comfortably above it (900); the heights are
    # untouched.
    base_w, base_h = 900, 860
    min_w, min_h = 860, 680
    try:
        try:
            factor = max(root.winfo_fpixels("1i") / 96.0, 1.0)
        except Exception:
            factor = 1.0
        max_w = max(root.winfo_screenwidth() - 80, 320)
        max_h = max(root.winfo_screenheight() - 80, 320)
        w = min(int(base_w * factor), max_w)
        h = min(int(base_h * factor), max_h)
        root.geometry(f"{w}x{h}")
        root.minsize(min(int(min_w * factor), max_w), min(int(min_h * factor), max_h))
    except Exception:
        pass


class SettingsApp:
    """The single-window app. Widgets store *semantic* state (a test indicator
    holds a KeyStatus, a hotkey row holds its combo) and render text from it, so a
    mid-test / mid-capture language switch re-renders correctly via render_all()."""

    def __init__(self, root: tk.Tk, first_run: bool):
        self.root = root
        self.first_run = first_run

        # Crash reporting first (#240): the app runs with all three streams on DEVNULL
        # (#222/#227), so Tk's default handler -- a stderr print -- discards every
        # exception a widget callback raises. Hanging our own handler on the root as an
        # instance attribute is tkinter's documented override path, and doing it here
        # rather than in main() means every entry point that builds the real app (the
        # tool's spawn, the render harness, the display-gated ladder checks) is wired
        # the same way. The counter must exist before the wiring, since the handler
        # reads it. Anything raised outside a callback -- construction, mainloop
        # itself -- is main()'s try/except instead; the two lanes meet without a gap.
        self._error_log_count = 0
        self.root.report_callback_exception = self._report_callback_exception

        # Theme first (#155, D-010): pin clam + our styles/fonts before any widget
        # is built, so every entry point (the app, the render harness, a test) gets
        # the same window. Returns the design tokens the builders use (fonts, the
        # DPI-aware sp() helper); _column_px is the measured cap for the centred
        # content column (§4.4). apply_theme guards the steps that can realistically
        # fault (theme pick, family lookup, font reconfigure). Holding self.theme for
        # the window's whole life is also what keeps its named fonts alive -- tkinter
        # deletes a Font from Tk once its last Python reference drops.
        self.theme = settings_theme.apply_theme(root)
        self._column_px = self.theme.column_px()
        _enable_dark_title_bar(root)   # OS-drawn bar joins the dark page (no-op off-Windows)
        _set_window_icon(root)         # realized by the line above, so both icon sizes land (D-016)
        # Once more from the running loop (#296): while __init__ builds the window the
        # process pumps no messages, so the shell can create the taskbar button before
        # this window can answer for its icon. The call is idempotent and self-guarded.
        try:
            root.after_idle(_set_window_icon, root)
        except Exception:
            pass

        # Re-render registries: simple text-bearing widgets and link widgets.
        self._text_widgets = []     # (widget, string-key)
        self._link_widgets = []     # (widget, text-key, url-key)

        # per-provider widget handles + state
        self._entries = {}
        self._reveal_btns = {}
        self._test_btns = {}
        self._indicators = {}
        self._soniox_balance_note = None   # #179: shown only after a green Soniox test
        self._revealed = {p: False for p in _PROVIDERS}
        self._test_state = {}       # provider -> None | "testing" | KeyStatus
        # A generation stamp per provider, bumped on every test launch AND on every
        # field edit; a poll result whose stamp no longer matches the current one is
        # stale (its key was edited mid-test) and is discarded, so a green light can
        # never render against a key it wasn't tested against.
        self._test_gen = {p: 0 for p in _PROVIDERS}
        self._test_queue = {p: queue.Queue() for p in _PROVIDERS}
        self._combo_labels = {}     # action -> tk.Label
        self._armed = None          # the action currently capturing a keypress
        # #335: a generation stamp for the wait between "Change…" was clicked and the
        # running tool confirming that its hotkeys are released. Every new arm and
        # every disarm bumps it, which retires a wait still in flight -- so a double
        # click or a jump to another row can never arm the row the user left behind.
        self._arm_wait_gen = 0
        # The Machine Room's reset button (#282). It is built in settings mode only,
        # so it stays None in the wizard -- _set_rail_waiting has to be able to ask
        # either way.
        self.reset_btn = None

        # Per-tab scroll region (#180): a canvas per notebook page, filled by
        # _scrollable_tab in tab-build order so its index parallels _tab_frames;
        # _active_canvas is the visible tab's canvas (the wheel/key scroll target).
        self._tab_canvases = []
        self._active_canvas = None
        # Bank sub-120 wheel deltas so precision touchpads (which send deltas well
        # under one 120-notch) accumulate into whole scroll steps instead of each
        # truncating to zero (#180).
        self._wheel_accum = 0
        # #203: wraplength for canvas-body labels is set top-down, once per settled
        # canvas width, not per label <Configure> -- each wraplength change forces a
        # full GDI text remeasurement, and binding that to every label's <Configure>
        # cost seconds on Windows (the initial layout steps through several real
        # widths). _wrap_labels is the registry _register_wrap fills; the flag
        # coalesces many width changes in one settle into a single _push_wraps pass.
        self._wrap_labels = []
        self._wrap_push_pending = False

        # Frozen-rail latch (#202): set once _restart_and_relaunch begins its wait, it
        # makes update_rail / _render_rail early-return so a tab change or language
        # toggle during the wait can't re-enable Back or repaint the "Restarting…"
        # label. Never cleared -- every restart path ends in root.destroy().
        self._restarting = False

        # ---- load state from the CP1 IO (the GUI's own live view) --------------
        load_error = None
        try:
            # The reader's warning is dropped on purpose: the window makes no
            # statements about file health (#326, D-026). The log carries it, and
            # the save re-probes the file itself for the backup lane (#263).
            personal, _warning = settings_io.read_personal_settings(
                config.SCRIPT_DIR / "personal_settings.json")
        except Exception as e:
            # A locked file (the bytes cannot be read): continue with empty state;
            # every save will abort the same way until the user fixes it (nothing
            # is clobbered). A non-UTF-8 file is NOT this class since D-026: it is
            # a whole-file loss a save backs up and rewrites.
            personal, load_error = {}, e

        hk = personal.get("hotkeys")
        hk = hk if isinstance(hk, dict) else {}
        # Start from exactly what the running tool would register (junk tolerated).
        self.hotkeys_state = config.apply_hotkey_overrides(config.DEFAULT_HOTKEYS, hk)[0]

        # Push-to-talk (#233): the toggle shows what the TOOL would do with this file --
        # read_ptt_enabled applies config.py's boolean-only rule, so a hand-typed "yes"
        # shows OFF rather than promising a gesture that never fires. _loaded is frozen
        # here so _save can tell an untouched toggle (-> leave the whole push_to_talk
        # block exactly as found, D-002) from a real change.
        self._ptt_enabled_loaded = settings_io.read_ptt_enabled(personal)

        # The engine field shows the engine the tool would actually START on
        # (#193, D-008): the `defaults.api` pin if the file carries a valid one,
        # else the engine remembered from the last switch, else the
        # built-in default. Showing only the pin would name an engine the tool
        # will not open on whenever a memory exists.
        api = None
        dblk = personal.get("defaults")
        if isinstance(dblk, dict):
            api = dblk.get("api")
        self._pinned_api = api if api in config.AVAILABLE_APIS else None
        remembered = engine_memory.read_last_engine(
            engine_memory.state_path(config.SCRIPT_DIR), config.AVAILABLE_APIS)
        # Two-mode engine control (#198): "fixed" means a defaults.api pin is in
        # force (the fixed-mode radio list), "remember" means start on the engine last
        # selected with a hotkey (the #193 memory, shown read-only). A valid
        # pin's PRESENCE decides the loaded mode -- a hand-written pin is itself a
        # prior explicit "always start with X" choice (D-008: presence, not
        # difference from the built-in default).
        self._mode_loaded = "fixed" if self._pinned_api is not None else "remember"
        # The fixed-mode radio-list selection (#201). Seeded to the pin, else the
        # remembered/built-in engine, so a later flip to fixed starts on a sensible
        # engine rather than the first carousel slot.
        shown = self._pinned_api or remembered or config.BUILTIN_DEFAULT_API
        self.engine_index = config.AVAILABLE_APIS.index(shown)
        # Save-time engine-selection check (#193): only a field an engine was actually
        # SELECTED in by the user is persisted, so merely displaying a remembered
        # engine never promotes it into a pin.
        self._engine_index_loaded = self.engine_index
        # The engine named next to the remember radio: the real memory if one
        # exists, else the built-in default (so the user sees exactly what remember
        # mode will start on before saving). Read-only -- nothing in the window moves
        # it, and the app writes no engine memory at all (D-028).
        self._remember_display_api = remembered or config.BUILTIN_DEFAULT_API
        # Whether a real memory backs the remember display -- picks the
        # "currently remembered" vs "no switch recorded yet" wording.
        self._has_memory = remembered is not None

        ui = personal.get("ui")
        lang = ui.get("language") if isinstance(ui, dict) else None
        if lang not in ("de", "en"):
            # No stored choice: German on a German Windows display language, else
            # English (D-033). Read-only -- opening the window writes nothing (D-014).
            lang = strings.default_ui_language()
        self.lang = lang

        # Title the window as early as possible (#196, D-009): the focus-existing
        # remedy matches on this exact title, and _build_ui below can take a moment
        # (#178/#180 growth) during which an untitled "tk" window would be unfindable
        # by a repeat launch. render_all() re-sets the same value harmlessly later.
        try:
            self.root.title(strings.t(
                "app.title.firstrun" if self.first_run else "app.title.settings",
                self.lang))
        except tk.TclError:
            pass

        # tk vars (root already exists)
        self.lang_var = tk.StringVar(value=self.lang)
        # The shared engine-mode radio var (#198), seeded to the loaded mode.
        self.mode_var = tk.StringVar(value=self._mode_loaded)
        self.switch_vars = {name: tk.BooleanVar(value=on) for name, on in
                            settings_io.read_switches(
                                config.SCRIPT_DIR / "personal_settings.json").items()}
        env = settings_io.read_env(config.SCRIPT_DIR / ".env")
        self._key_vars = {p: tk.StringVar(value=env.get(var, ""))
                          for p, (var, _check) in _PROVIDERS.items()}
        # The load-time snapshot of what the key fields were filled with, per .env
        # var: since #328 it is the state a save compares the fields against, so a
        # field the user CLEARED can be told from one that was empty all along
        # (settings_io.resolve_env_save_updates, D-026). Never
        # refreshed: after a successful save the window is gone anyway, and after an
        # aborted one this is still exactly what the fields were shown with. An
        # unreadable/ANSI .env reads as no keys here -- a save that then writes
        # something is stopped before the first write (#291, _save's pre-flight names
        # the file) and a keyless one says so rather than claiming no key was found
        # anywhere (#294). Keyed off _PROVIDERS, the same table _live_env reads.
        self._stored_env = {var: env.get(var, "") for var, _check in _PROVIDERS.values()}

        self._build_ui()

        # Field-edit traces added AFTER prefill so the initial prefill isn't seen as a user edit.
        for p, var in self._key_vars.items():
            var.trace_add("write", lambda *a, p=p: self._on_field_edit(p))

        self.render_all()

        if load_error is not None:
            # A read failure at load is NOT a save failure -- use the dedicated
            # load-failure text so the user isn't told "saving failed" before touching
            # anything (the file is untouched; a later save aborts the same way).
            messagebox.showerror(
                strings.t("dlg.loadfail.title", self.lang),
                strings.t("dlg.loadfail.body", self.lang) + "\n\n" + str(load_error))

        root.protocol("WM_DELETE_WINDOW", self.root.destroy)
        # #335: whichever way this window goes, take an open suspend request with it,
        # so the tool registers its hotkeys again at its next poll. Nothing else would
        # bring them back -- the tool holds a release for as long as the request stands
        # (D-031). Deliberately NOT a close handler -- D-014 keeps that literally
        # root.destroy -- but a cleanup inside the teardown, which is why it covers
        # [X], Cancel and the restart path alike. A <Destroy> bound here also fires
        # for every child widget, hence the filter in the handler.
        root.bind("<Destroy>", self._on_destroy)

    def _on_destroy(self, event):
        if event.widget is self.root:
            # The same bump every disarm does: an arm still waiting for the tool's
            # ACK retires here, so no pending poll can arm a row in a window that no
            # longer exists.
            self._arm_wait_gen += 1
            restart_signal.clear_signal(
                restart_signal.suspend_request_path(config.SCRIPT_DIR))

    # ------------------------------------------------------------ crash reporting
    def _report_callback_exception(self, exc, val, tb):
        """Where Tk routes every exception a widget callback raises (#240).

        `CallWrapper.__call__` catches everything but SystemExit and hands it to
        `Misc._report_exception` -> `root.report_callback_exception`, which __init__
        pointed here. Covered by that route: command callbacks, bind handlers,
        `after`/`after_idle`, variable traces, the WM_DELETE_WINDOW protocol. NOT
        covered: the key-check worker thread (it contains itself by contract, #205)
        and anything raised outside a callback (main()'s wrap).

        Writing the block is the whole job. The window stays usable because Tk already
        consumed the exception at the callback boundary and keeps dispatching -- that
        is the unchanged default, not something this handler arranges. Delegating to
        the stock handler afterwards is additive: production sends its stderr to
        DEVNULL, but a console or Xvfb start keeps the traceback it prints today.
        Never raises (it cannot afford to, being the crash path) and touches no
        widget, so it can never trigger a callback of its own.
        """
        try:
            self._error_log_count += 1
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            if self._error_log_count <= _ERROR_LOG_CAP:
                settings_visibility.append_log_line(
                    config.LOG_FILE, settings_visibility.format_error_block(
                        stamp, "callback", exc, val, tb))
            elif self._error_log_count == _ERROR_LOG_CAP + 1:
                settings_visibility.append_log_line(
                    config.LOG_FILE, settings_visibility.format_settings_line(
                        stamp, "error",
                        f"further callback errors suppressed after {_ERROR_LOG_CAP}"))
        except Exception:
            pass
        try:
            tk.Tk.report_callback_exception(self.root, exc, val, tb)
        except Exception:
            # The stock handler prints to sys.stderr, which is None in a bare pythonw
            # start -- its own docstring says applications should override it for
            # exactly that case. Guarded separately so the log write above stands
            # whatever the delegation does.
            pass

    # ------------------------------------------------------------------ helpers
    def _reg(self, widget, key):
        """Register a text-bearing widget for language re-render and set it now."""
        self._text_widgets.append((widget, key))
        widget.config(text=strings.t(key, self.lang))
        return widget

    def _register_wrap(self, lbl):
        """Register a wrapping label for the coalesced wrap pass (#203). Every wrapping
        label -- prose, dynamic prose, the hotkey capture line, the wizard subtitle --
        goes through one mechanism: its own <Configure> stores the label's realized width
        and schedules a single idle _push_wraps, which is the ONLY place wraplength is
        actually set. Deferring the set is the fix: each wraplength change forces a full
        GDI text remeasurement, and the initial layout steps a label through several real
        widths, so setting wraplength on every <Configure> (the pre-fix behaviour) cost
        seconds of native layout work per open on Windows. Keeping wraplength fixed
        through the storm lets Tk reuse the cached text layout, and the push then measures
        each label once per settled width.

        Trade-off: until the first push runs, wraplength is 0, so a label is one line at
        its natural width. The push runs at idle before Tk redraws, so under X11 the
        window was never painted before wrapping completed (0 of 107 Expose events seen
        early); but paint-before-push is not structurally guaranteed, so a brief
        unwrapped first frame on Windows is possible -- answered by the maintainer's
        hands-on/first-paint measurement, not provable off-Windows."""
        self._wrap_labels.append(lbl)
        lbl.bind("<Configure>", self._on_wrap_configure)

    def _on_wrap_configure(self, event):
        # Store the label's OWN realized width (reliable and per-label -- unlike reading
        # winfo_width later, which can race the body-pin propagation) and coalesce the
        # expensive wraplength set into one idle pass (#203).
        event.widget._pending_wrap_width = event.width
        self._schedule_wrap_push()

    def _schedule_wrap_push(self):
        """Coalesce the many <Configure>s of one settle into a single wrap pass (#203),
        so each label's wraplength (and its GDI remeasurement) is set once per settle,
        not once per intermediate width step."""
        if not self._wrap_push_pending:
            self._wrap_push_pending = True
            try:
                self.root.after_idle(self._push_wraps)
            except Exception:
                self._wrap_push_pending = False

    def _push_wraps(self):
        """The one place wraplength is set (#203): for each registered label, wrap it to
        the width its last <Configure> reported, guarded so an unchanged value skips the
        GDI remeasurement. A label whose geometry has not settled is skipped and picked
        up by its next <Configure>: width <= 1 is a not-yet-sized (hidden) tab, and a
        width above the window bound (below) is a not-yet-pinned label still at its full
        single-line natural width -- writing either would only set a garbage wraplength.
        This is self-correcting: the settled <Configure> always arrives once the body pin
        propagates. Never raises -- a torn-down widget just skips."""
        self._wrap_push_pending = False
        # The upper bound for a settled label width is the window width -- nothing can be
        # wider than the toplevel. A canvas-body label caps below that at _column_px; a
        # root-chrome label (the wizard subtitle) can span the full width. A
        # stored width above this bound is a not-yet-pinned label still at its full
        # single-line natural width, so skip it (a max() fallback covers an unmapped
        # root whose winfo_width is still 1).
        try:
            cap = max(self._column_px, self.root.winfo_width())
        except tk.TclError:
            cap = self._column_px
        for lbl in self._wrap_labels:
            try:
                w = getattr(lbl, "_pending_wrap_width", None)
                if w is None or w <= 1 or w > cap:
                    continue
                wl = settings_visibility.wrap_length(w)
                if wl != getattr(lbl, "_last_wraplength", None):
                    lbl._last_wraplength = wl
                    lbl.configure(wraplength=wl)
            except tk.TclError:
                pass

    def _prose(self, parent, key, surface="", **kw):
        """A left-justified explainer label that wraps to its own width. `surface`
        picks the style for the surface it sits on -- "" (page), "Muted.",
        "Card.", "Card.Muted.", "Card.Small." ... -- resolved by dotted style-name
        fallback; a caller may still override with an explicit style=."""
        kw.setdefault("style", surface + "TLabel")
        lbl = ttk.Label(parent, justify="left", **kw)
        self._reg(lbl, key)
        self._register_wrap(lbl)
        return lbl

    def _prose_dyn(self, parent, surface="", **kw):
        """A wrapping explainer label that is deliberately NOT registered for
        language re-render -- its text is a format string (e.g. done.loop.body with
        {start}/{stop}), so render_all must not blind-t() it into raw '{start}'. Its
        owner re-renders it by hand from semantic state (the live hotkey combos).
        `surface` picks the style variant exactly as in _prose."""
        kw.setdefault("style", surface + "TLabel")
        lbl = ttk.Label(parent, justify="left", **kw)
        self._register_wrap(lbl)
        return lbl

    def _link(self, parent, text_key, url_key, bg=PAGE):
        """A blue, underlined, hand-cursor label that opens url_key in a browser.
        tk.Label ignores ttk styles, so it takes the shared underlined link font
        and an explicit background for the surface it sits on (#155): on a white
        page a default-grey label would otherwise draw a grey box around the link."""
        lbl = tk.Label(parent, fg=LINK_COLOR, cursor="hand2", background=bg,
                       font=self.theme.link_font)
        self._link_widgets.append((lbl, text_key, url_key))
        lbl.config(text=strings.t(text_key, self.lang))
        lbl.bind("<Button-1>",
                 lambda e, uk=url_key: webbrowser.open(strings.t(uk, self.lang)))
        return lbl

    def _tab_link(self, parent, text_key, tab_key, bg=PAGE):
        """A blue, underlined, hand-cursor label that selects another notebook tab
        (in-app navigation, #197). Unlike _link (which opens a URL) it stays inside
        the window; text re-renders through the standard text registry (via _reg),
        not _link_widgets (that registry is URL-keyed). The target is addressed by
        tab KEY, so a tab reorder can never point the jump at the wrong page. Same
        shared link font + explicit surface background as _link (#155)."""
        lbl = tk.Label(parent, fg=LINK_COLOR, cursor="hand2", background=bg,
                       font=self.theme.link_font)
        self._reg(lbl, text_key)
        lbl.bind("<Button-1>", lambda e, tk_=tab_key: self._goto_tab(tk_))
        return lbl

    def _section(self, parent, heading_key, level="H1", pady=(0, 0)):
        """A section heading (H1/H2 style), registered for language re-render.
        Terminal-style (#228): the heading sits in a row with a
        stretching hairline rule to its right -- the settings twin of the console's
        labelled zone separators (`== MODEL ==...`). The row packs itself with the
        caller's pady, like the bare label used to; returns the heading label."""
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=pady)
        lbl = ttk.Label(row, style=level + ".TLabel")
        self._reg(lbl, heading_key)
        lbl.pack(side="left")
        ttk.Frame(row, style="Hair.TFrame", height=1).pack(
            side="left", fill="x", expand=True, padx=(self.theme.sp(8), 0))
        return lbl

    def _card(self, parent, heading_key=None):
        """The card pattern (#155): a bordered, faint blue-grey Frame with an
        optional H2 heading. The caller packs children straight into the returned
        frame; every ttk child needs a Card.-surfaced style and every tk child
        (links, chips) an explicit CARD background, since neither inherits it."""
        card = ttk.Frame(parent, style="Card.TFrame",
                         padding=(self.theme.sp(14), self.theme.sp(12)))
        if heading_key:
            h = ttk.Label(card, style="Card.H2.TLabel")
            self._reg(h, heading_key)
            h.pack(anchor="w", pady=(0, self.theme.sp(6)))
        return card

    def _switch(self, card, name, label_key, note_key):
        """A checkbox for one of config.SWITCHES with a line of explanation under it.
        _save reads the variable, so there is nothing else to wire up."""
        cb = ttk.Checkbutton(card, style="Card.TCheckbutton",
                             variable=self.switch_vars[name])
        self._reg(cb, label_key)
        cb.pack(anchor="w")
        self._prose(card, note_key, surface="Card.Muted.").pack(
            fill="x", padx=(self.theme.sp(24), 0), pady=(0, self.theme.sp(6)))

    def _goto_tab(self, tab_key):
        # Select by _TAB_KEYS position, never a magic int; a mistyped/removed key
        # just does nothing rather than crashing the click.
        try:
            self.notebook.select(_TAB_KEYS.index(tab_key))
        except Exception:
            pass

    # -------------------------------------------------------------- UI assembly
    def _build_ui(self):
        # rail first (pinned bottom), then header (top), then notebook (fills).
        self._build_rail()
        self._build_header()
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(side="top", fill="both", expand=True, padx=8, pady=(2, 0))
        self._tab_frames = [
            # welcome FIRST so its _scrollable_tab appends _tab_canvases[0], keeping
            # that list index-parallel to _tab_frames (#180); Python evaluates the
            # list literal left-to-right, so listing it first guarantees it.
            self._build_welcome_tab(),
            self._build_provider_tab(),
            self._build_hotkeys_tab(),
            self._build_behavior_tab(),
            self._build_machine_tab(),
            self._build_done_tab(),
        ]
        for frame, key in zip(self._tab_frames, _TAB_KEYS):
            self.notebook.add(frame, text=strings.t(key, self.lang))
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        # Wheel + keyboard scrolling for the visible tab (#180). ONE global handler
        # set keyed to self._active_canvas, which _on_tab_changed swaps on tab change --
        # deterministic, and it sidesteps the <Enter>/<Leave> rebind idiom that misfires
        # here (the body's labels are canvas descendants, so pointer-into-content fires
        # <Leave> on the canvas). PageUp/PageDown/Home/End only -- not the arrows, which
        # would hijack the caret in the key Entry fields and the capture labels.
        if self._tab_canvases:
            self._active_canvas = self._tab_canvases[0]
        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        for seq in ("<Prior>", "<Next>", "<Home>", "<End>"):
            self.root.bind_all(seq, self._on_scroll_key)

    def _build_header(self):
        header = ttk.Frame(self.root, style="Header.TFrame",
                           padding=(self.theme.sp(20), self.theme.sp(14),
                                    self.theme.sp(20), self.theme.sp(10)))
        header.pack(side="top", fill="x")
        # Only frames take a frame style; a Header.TFrame on the title label would
        # render the frame layout and silently drop the text (#155).
        lang_frame = ttk.Frame(header, style="Header.TFrame")
        lang_frame.pack(side="right", anchor="ne")
        # The two radio labels name themselves and never translate. A fixed
        # order, not a preselection: the default language follows the display
        # language (D-033), the order does not.
        ttk.Radiobutton(lang_frame, text=strings.t("lang.en", "en"), value="en",
                        variable=self.lang_var, command=self._on_lang).pack(side="left")
        ttk.Radiobutton(lang_frame, text=strings.t("lang.de", "de"), value="de",
                        variable=self.lang_var, command=self._on_lang).pack(side="left")
        # Terminal masthead (#228), one line: pixel gear +
        # the console's block wordmark + a static "Settings" suffix. The art is
        # drawn as PIXELS on canvases, not font glyphs: each console half-block
        # char (▀/▄/█) is two stacked cells of a pixel grid, so the mark renders
        # crisply on every system regardless of which fonts carry the Block
        # Elements range (the Xvfb harness's core-font Tk has none, and even on
        # Windows a fallback family's block coverage is not a given). "Settings"
        # stays English in both UI languages on purpose -- a brand lockup like
        # the console's own untranslated face, not copy -- so neither piece is
        # _reg-istered.
        mast = ttk.Frame(header, style="Header.TFrame")
        mast.pack(side="top", anchor="w", pady=(0, self.theme.sp(6)))
        px = self.theme.sp(3)
        gear_bits = [[{"#": 1.0, "+": 0.5}.get(ch, 0.0) for ch in row]
                     for row in _GEAR_PIXELS]
        # The gear renders on a finer grain than the wordmark (~70 % cell
        # size): same 15x15 matrix, smaller icon, so the lockup leads with
        # the name rather than the ornament. Pack centers it vertically.
        gear_px = max(round(px * 0.7), 1)
        self._pixel_canvas(mast, gear_bits, gear_px).pack(
            side="left", padx=(0, self.theme.sp(10)))
        self._pixel_canvas(mast, self._halfblock_bits(console_ui.WM), px).pack(
            side="left")
        tk.Label(mast, text="Settings", font=self.theme.title_font,
                 fg=ACCENT, bg=PAGE).pack(side="left", padx=(self.theme.sp(15), 0))
        if self.first_run:
            # The wizard keeps its greeting under the masthead; the everyday mode
            # needs no second title -- the masthead already says Settings.
            self.title_lbl = ttk.Label(header, style="Title.TLabel")
            self._reg(self.title_lbl, "welcome.heading")
            self.title_lbl.pack(side="top", anchor="w")
            self._prose(header, "welcome.sub", surface="Muted.").pack(
                side="top", anchor="w", fill="x", pady=(self.theme.sp(4), 0))
        # A 1px hairline under the header so it reads as chrome above the tabs (#155).
        ttk.Frame(self.root, style="Hair.TFrame", height=1).pack(side="top", fill="x")

    @staticmethod
    def _halfblock_bits(rows):
        """Decode console half-block art (▀ top pixel, ▄ bottom, █ both) into
        pixel bit-rows: one char cell becomes two stacked cells of the grid."""
        grid = []
        for row in rows:
            grid.append([ch in "▀█" for ch in row])
            grid.append([ch in "▄█" for ch in row])
        return grid

    def _pixel_canvas(self, parent, bitrows, px, fill=TEXT_COLOR, dim=MUTED):
        """Render pixel-art rows as a canvas of square `px` cells. Rows hold
        pixel levels: booleans (half-block art) or 0/0.5/1 floats (the gear,
        whose half-lit pixels render in `dim` -- poor man's anti-aliasing).
        Square cells keep the terminal aspect for half-block art (a char cell
        is px wide, 2*px tall); sp()-derived px scales with DPI. A few hundred
        one-off rectangles -- drawn once, never touched again."""
        w = max(len(bits) for bits in bitrows) * px
        h = len(bitrows) * px
        canvas = tk.Canvas(parent, width=w, height=h, bg=PAGE,
                           highlightthickness=0, borderwidth=0)
        for y, bits in enumerate(bitrows):
            for x, level in enumerate(bits):
                if level:
                    canvas.create_rectangle(x * px, y * px,
                                            (x + 1) * px, (y + 1) * px,
                                            fill=fill if level >= 1 else dim,
                                            width=0)
        return canvas

    def _build_rail(self):
        rail = ttk.Frame(self.root, style="Rail.TFrame",
                         padding=(self.theme.sp(20), self.theme.sp(10),
                                  self.theme.sp(20), self.theme.sp(12)))
        rail.pack(side="bottom", fill="x")
        # A 1px hairline above the rail, mirroring the header's (#155). Packed
        # bottom AFTER the rail so it sits just above it.
        ttk.Frame(self.root, style="Hair.TFrame", height=1).pack(side="bottom", fill="x")
        # The primary action (Save / Next) carries the one filled navy accent; the
        # secondary (Cancel / Back) is a quiet card-surfaced outline button, so the
        # two are no longer visually identical (#155).
        if self.first_run:
            self.next_btn = ttk.Button(rail, style="Primary.TButton",
                                       command=self._on_next)
            self.next_btn.pack(side="right")
            self.back_btn = ttk.Button(rail, style="Card.TButton",
                                       command=self._on_back)
            self.back_btn.pack(side="right", padx=(0, self.theme.sp(8)))
        else:
            self.cancel_btn = ttk.Button(rail, style="Card.TButton",
                                         command=self.root.destroy)
            self.cancel_btn.pack(side="right")
            self.save_btn = ttk.Button(rail, style="Primary.TButton",
                                       command=self._save)
            self.save_btn.pack(side="right", padx=(0, self.theme.sp(8)))

    def _scrollable_tab(self):
        """A notebook page whose body scrolls vertically when it overflows (#180).

        Returns (outer, body): `outer` is what the caller hands to notebook.add();
        `body` is the padded frame the caller packs into exactly as it used to pack
        into a plain ttk.Frame(self.notebook, padding=12). The header and rail live on
        self.root, OUTSIDE every one of these, so they can never be scrolled away or
        clipped -- only a tab's own content scrolls. Vertical only: the inner body is
        pinned to the canvas width, so fill='x' children and the _prose wrap behave
        exactly as before and nothing ever needs horizontal scrolling."""
        outer = ttk.Frame(self.notebook)
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0)
        # Match the themed frame background so the canvas never shows a band behind
        # or below the ttk content. TFrame IS the page surface (#155, D-010): the
        # theme paints it white (PAGE), so this must track the TFrame style or a
        # grey band would show -- settings_theme is the single place they are kept
        # in sync.
        try:
            bg = ttk.Style().lookup("TFrame", "background")
            if bg:
                canvas.configure(background=bg)
        except Exception:
            pass

        vbar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        body = ttk.Frame(canvas, padding=(self.theme.sp(20), self.theme.sp(16)))
        win = canvas.create_window((0, 0), window=body, anchor="nw")

        canvas.grid(row=0, column=0, sticky="nsew")
        # vbar is grid()/grid_remove()'d on demand by _autohide (starts hidden).
        self._tab_canvases.append(canvas)   # index parallels self._tab_frames

        # #203: all three reconfigure handlers below carry an equal-value guard so each
        # is a no-op once its output is stable and synthesizes no further <Configure>,
        # which stops the reactions (body -> scrollregion -> auto-hide grid -> canvas
        # width -> body width/centre) from re-triggering each other. The guards are
        # necessary but not sufficient: the real cost was measuring text on every
        # wraplength change, which is now decoupled -- wrapping runs through the
        # coalesced _push_wraps (fed by each label's own <Configure>), which sets each
        # label's wraplength once per settle instead of re-measuring at every width
        # step. The auto-hide grid flip is the one width-changing edge, so gating it on
        # a real overflow-state change (_bar_shown) is what keeps the loop from
        # re-triggering; the others gate on their last value.
        def _autohide(lo, hi, c=canvas):
            # Flip the bar's grid ONLY on a real overflow-state change; grid/
            # grid_remove changes the canvas width, so an unconditional call is the
            # storm's main re-trigger. vbar.set stays unconditional (cheap, no
            # geometry side effect).
            want = settings_visibility.scrollbar_should_show(lo, hi)
            if want != getattr(c, "_bar_shown", None):
                c._bar_shown = want
                if want:
                    vbar.grid(row=0, column=1, sticky="ns")
                else:
                    vbar.grid_remove()
            vbar.set(lo, hi)
        canvas.configure(yscrollcommand=_autohide)

        def _update_region(c=canvas):
            # Recompute the scrollregion from the body bbox, but x-anchored at the
            # canvas origin (x1=0) rather than at the centred body's offset. A region
            # starting at that offset let Tk's confine clamp park the view right of the
            # content after a maximize -> restore on a wide screen; the body -- fully
            # off-view -- was then unmapped by the canvas, and an unmapped item is never
            # physically moved, so its <Configure> echo (the only scrollregion trigger)
            # never came: a permanent blank tab (#216). With x1=0 an origin of 0 is legal
            # at every size, so the view can never be parked off the body. The y-span is
            # the plain bbox height (body y is always 0), so the #180 scrolling/auto-hide
            # sees exactly the values it always did. Guard: an empty body returns None;
            # re-set only on a real change, so a settled body stops feeding the cascade
            # (#203).
            bbox = c.bbox("all")
            if not bbox:
                return
            region = (0, 0, bbox[2], bbox[3])
            if region != getattr(c, "_last_scrollregion", None):
                c._last_scrollregion = region
                c.configure(scrollregion=region)

        def _on_body_config(event, c=canvas):
            _update_region(c)
        body.bind("<Configure>", _on_body_config)

        def _on_canvas_config(event, c=canvas, w=win):
            # Pin the inner body to the canvas width (so fill='x' children get a
            # bounded width and _prose wraps), but cap it at the measured content
            # column and centre it (#155 §4.4): German prose otherwise runs ~110
            # chars wide on a maximised window. At the default window size the cap
            # barely bites. Vertical scrolling is unaffected -- xview stays unwired,
            # so the x-offset never scrolls sideways, and _overflows keys off
            # bbox[3] (bottom y), which the offset does not move. Re-pin only on a
            # real (width, x) change so a settled canvas stops re-wrapping (#203).
            width = min(event.width, self._column_px)
            x = max((event.width - width) // 2, 0)
            if (width, x) != getattr(c, "_last_body_geom", None):
                c._last_body_geom = (width, x)
                c.itemconfigure(w, width=width)
                c.coords(w, x, 0)
                # Refresh the scrollregion here as well, not only from the body's
                # <Configure> echo: after a big width drop the stale region has the view
                # parked off the body and the canvas has unmapped it -- an unmapped body
                # is never physically moved, so the echo never comes and the parked view
                # would freeze permanently, a blank tab (#216). The synchronous refresh
                # re-clamps the view onto the fresh, origin-anchored region, which remaps
                # the body; its late <Configure> then finds the region current and no-ops
                # through the guard.
                _update_region(c)
                # The body width change re-allocates its fill='x' labels, so each fires
                # its own <Configure> -> the coalesced wrap push runs from there (#203);
                # no push is triggered here, which would read pre-propagation widths.
        canvas.bind("<Configure>", _on_canvas_config)

        return outer, body

    # ---- welcome / overview tab ----
    def _build_welcome_tab(self):
        # The orientation page that opens the app in both modes (#197), rebuilt as a
        # guided onboarding path (#204): after the unchanged intro + live dictation
        # loop, a numbered setup path (1 key, 2 hotkeys, 3 optional startup) leads a
        # fresh user step by step, then the console-is-a-status-display reassurance
        # and the full-README pointer. Assistant-flavoured, never wizard-gated: the
        # numbers give order, every tab stays reachable by its own link. Teasers and
        # pointers only -- the canonical BYOK text stays on the Provider tab and the
        # full loop on the done tab. Built via _scrollable_tab like every other page
        # (mandatory for the index-parallel canvas, #180).
        outer, f = self._scrollable_tab()
        sp = self.theme.sp

        # 1) What it is (one-breath intro) -- the page lead. Unchanged (#204).
        self._section(f, "welcome.intro.heading", level="H1")
        self._prose(f, "welcome.intro.body").pack(fill="x", pady=(sp(2), sp(8)))

        # 2) The dictation loop from the LIVE hotkey state ({start}/{stop}) -- a
        #    shorter teaser than done.loop.body. The label is a format string, so it
        #    is NOT _reg-istered; _render_welcome_page fills it by hand. Unchanged.
        self.welcome_loop_lbl = self._prose_dyn(f)
        self.welcome_loop_lbl.pack(fill="x", pady=(0, sp(2)))
        self._tab_link(f, "welcome.loop.link", "done.tab").pack(anchor="w", pady=(0, sp(8)))

        # 3) The guided setup path -- the new core (#204), directly after the intro.
        #    A keeper separator (navigation is a different kind of content) + the
        #    existing "Set things up" heading, then three numbered step cards. The
        #    numbers live in the heading TEXT ("1 -- ..."), not a step-badge style;
        #    each card ends in a tab-link into the tab that holds the full walkthrough.
        ttk.Separator(f, orient="horizontal").pack(fill="x", pady=(sp(20), sp(16)))
        self._section(f, "welcome.next.heading", level="H2", pady=(0, sp(8)))
        self._build_welcome_step(f, "welcome.step1.heading", "welcome.step1.body",
                                 "welcome.byok.link", "provider.tab")
        self._build_welcome_step(f, "welcome.step2.heading", "welcome.step2.body",
                                 "welcome.link.hotkeys", "hotkeys.tab")
        self._build_welcome_step(f, "welcome.step3.heading", "welcome.step3.body",
                                 "welcome.link.behavior", "behavior.tab")

        # 4) The console is a status display (honest about the failed-start
        #    exception) -- moved below the setup path (#204): reassurance and
        #    orientation, not a setup step.
        self._section(f, "welcome.console.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "welcome.console.body").pack(fill="x", pady=(sp(2), sp(8)))

        # 5) The full-picture exit, correctly last.
        self._link(f, "welcome.link.readme", "url.readme").pack(
            anchor="w", pady=(sp(12), 0))
        return outer

    def _build_welcome_step(self, parent, heading_key, body_key, link_key, tab_key):
        # One numbered step card of the #204 guided setup path: the card's H2 is the
        # numbered heading ("1 -- ..."), then the body prose, then a tab-link into
        # the tab that carries the full walkthrough. Read-only -- Step 1 only points
        # at the Provider tab; no key is collected here (D-002). Mirrors the stacked
        # card shape of _build_preset_card.
        sp = self.theme.sp
        card = self._card(parent, heading_key)
        card.pack(side="top", fill="x", pady=(0, sp(8)))
        self._prose(card, body_key, surface="Card.").pack(fill="x")
        self._tab_link(card, link_key, tab_key, bg=CARD).pack(
            anchor="w", pady=(sp(6), 0))

    # ---- provider tab ----
    def _build_provider_tab(self):
        outer, f = self._scrollable_tab()
        sp = self.theme.sp
        self._section(f, "provider.keys.heading", level="H1")
        self._prose(f, "provider.keys.body").pack(fill="x", pady=(sp(2), sp(6)))
        self._prose(f, "provider.lanes.body").pack(fill="x", pady=(0, sp(8)))
        # Groq first (the free "try it now" lane), Soniox second (the quality lane),
        # ElevenLabs third -- the _PROVIDERS order.
        self._build_provider_card(f, "groq", "provider.groq.heading",
                                  "provider.groq.body", "url.groq_keys",
                                  "provider.field.groq")
        self._build_provider_card(f, "soniox", "provider.soniox.heading",
                                  "provider.soniox.body", "url.soniox_console",
                                  "provider.field.soniox")
        self._build_provider_card(f, "elevenlabs", "provider.elevenlabs.heading",
                                  "provider.elevenlabs.body", "url.elevenlabs_keys",
                                  "provider.field.elevenlabs")
        self._prose(f, "provider.keep_note", surface="Muted.").pack(fill="x", pady=(sp(6), 0))
        return outer

    def _build_provider_card(self, parent, provider, heading_key, body_key,
                             url_key, field_key):
        sp = self.theme.sp
        card = self._card(parent, heading_key)
        card.pack(fill="x", pady=(0, sp(12)))
        self._prose(card, body_key, surface="Card.").pack(fill="x", pady=(0, sp(6)))
        self._link(card, url_key, url_key, bg=CARD).pack(anchor="w", pady=(0, sp(10)))
        flbl = ttk.Label(card, style="Card.TLabel")
        self._reg(flbl, field_key)
        flbl.pack(anchor="w", pady=(0, sp(3)))
        # A flat, card-surfaced row (no second border) holds the key field + buttons.
        row = ttk.Frame(card, style="Plain.Card.TFrame")
        row.pack(fill="x")
        entry = ttk.Entry(row, textvariable=self._key_vars[provider], show="•")
        entry.pack(side="left", fill="x", expand=True)
        self._entries[provider] = entry
        rbtn = ttk.Button(row, width=10, style="Card.TButton",
                          command=lambda p=provider: self._toggle_reveal(p))
        rbtn.pack(side="left", padx=(sp(6), 0))
        self._reveal_btns[provider] = rbtn
        tbtn = ttk.Button(row, style="Card.TButton",
                          command=lambda p=provider: self._test_key(p))
        self._reg(tbtn, "btn.test_key")
        tbtn.pack(side="left", padx=(sp(6), 0))
        self._test_btns[provider] = tbtn
        # The verdict line wraps inside the card (#231): the verdicts are full
        # sentences and used to clip at the column edge, hiding exactly the reassuring
        # "saving works anyway" tail. fill="x" is load-bearing, not cosmetic: without it
        # pack hands the label its OWN requested width, so each wraplength push shrinks
        # it and the next one shrinks it again, down to the 120px floor -- a narrow
        # ribbon of text, worse than the clipping. fill="x" pins the width to the card,
        # so the wrap is computed from a width the text cannot influence.
        ind = ttk.Label(card, style="Card.TLabel", justify="left")
        ind.pack(anchor="w", fill="x", pady=(sp(6), 0))
        self._indicators[provider] = ind
        self._register_wrap(ind)
        # #179: a Soniox-only reminder under the card that a green test proves the
        # key, not the account balance. Toggled from _render_indicator by the test
        # verdict; not _reg-istered (its text is state-driven, re-rendered via
        # render_all() -> _render_indicator on a language switch).
        if provider == "soniox":
            self._soniox_balance_note = self._prose_dyn(card, surface="Card.Small.")
            # fill="x" for the same load-bearing reason as the verdict line above: it
            # wraps, so its width must come from the card, not from its own text.
            self._soniox_balance_note.pack(anchor="w", fill="x", pady=(sp(3), 0))

    def _toggle_reveal(self, provider):
        revealed = not self._revealed[provider]
        self._revealed[provider] = revealed
        self._entries[provider].config(show="" if revealed else "•")
        self._render_reveal_btn(provider)

    def _render_reveal_btn(self, provider):
        key = "provider.reveal.hide" if self._revealed[provider] else "provider.reveal.show"
        self._reveal_btns[provider].config(text=strings.t(key, self.lang))

    # ---- provider "Test key" (off the UI thread) ----
    def _on_field_edit(self, provider):
        # Editing a field voids any pending/shown verdict: bump the generation so an
        # in-flight test's result is discarded when it lands, reset the indicator to
        # idle, and re-enable the test button (so a mid-test edit can't leave it stuck
        # disabled). That verdict is ALL an edit touches (D-028): it describes this
        # field's exact text, while nothing else in the window reads a key field
        # before the save.
        self._test_gen[provider] += 1
        self._test_state[provider] = None
        self._test_btns[provider].config(state="normal")
        self._render_indicator(provider)

    def _test_key(self, provider):
        key = self._key_vars[provider].get()
        # Stamp this launch; the worker tags its result with the same stamp so the
        # poll can tell it apart from a run a later edit/launch has superseded.
        self._test_gen[provider] += 1
        gen = self._test_gen[provider]
        self._test_btns[provider].config(state="disabled")
        self._test_state[provider] = "testing"
        self._render_indicator(provider)
        checker = _PROVIDERS[provider][1]
        q = self._test_queue[provider]

        def work():
            try:
                result = checker(key)
            except Exception:
                # key_check never raises by contract; belt-and-braces so a stray failure
                # degrades to a verdict instead of a dead worker. INCONCLUSIVE, not
                # UNREACHABLE: "no judgement on the key, saving works" holds for any
                # failure here, while UNREACHABLE's "check your internet" would send the
                # user hunting network problems for a fault inside the tool (#205).
                result = key_check.KeyResult(KeyStatus.INCONCLUSIVE, "error")
            q.put((gen, result))

        threading.Thread(target=work, daemon=True).start()
        self.root.after(100, lambda p=provider: self._poll_test(p))

    def _poll_test(self, provider):
        try:
            gen, result = self._test_queue[provider].get_nowait()
        except queue.Empty:
            self.root.after(100, lambda p=provider: self._poll_test(p))
            return
        if gen != self._test_gen[provider]:
            # A field edit (or a newer test launch) superseded this run: its verdict
            # is against a key that is no longer in the field -- discard it. Whoever
            # superseded it already owns the button/indicator state.
            return
        self._test_state[provider] = result.status
        self._test_btns[provider].config(state="normal")
        self._render_indicator(provider)

    def _render_indicator(self, provider):
        lbl = self._indicators[provider]
        state = self._test_state.get(provider)
        # #179: the Soniox balance reminder rides on a VALID verdict only -- cleared
        # for every other state (idle, testing, and each non-VALID verdict). It runs
        # before the early returns so a field edit (state -> None) also clears a
        # previously shown note.
        if provider == "soniox" and self._soniox_balance_note is not None:
            self._soniox_balance_note.config(
                text=strings.t("test.valid.soniox_balance", self.lang)
                if state == KeyStatus.VALID else "")
        if state is None:
            lbl.config(text="", foreground=GREY)
            return
        if state == "testing":
            lbl.config(text=strings.t("test.testing", self.lang), foreground=GREY)
            return
        # glyph + color + text together (never color alone -- accessibility).
        # INCONCLUSIVE is amber, not red: the server answered without judging the key,
        # so nothing is broken (#205) -- and red stays reserved for a real error. Grey
        # would blur it into UNREACHABLE, which is precisely the distinction the verdict
        # exists to draw. Every KeyStatus member needs a row here: the lookup below is
        # deliberately hard, and test_settings_io pins the coverage.
        table = {
            KeyStatus.VALID: ("✓", GREEN, "test.valid"),
            KeyStatus.INVALID: ("✗", RED, "test.invalid"),
            KeyStatus.INCONCLUSIVE: ("▲", AMBER, "test.inconclusive"),
            KeyStatus.UNREACHABLE: ("●", GREY, "test.unreachable"),
        }
        glyph, color, key = table[state]
        lbl.config(text=f"{glyph}  {strings.t(key, self.lang)}", foreground=color)

    # ---- hotkeys tab ----
    def _build_hotkeys_tab(self):
        outer, f = self._scrollable_tab()
        sp = self.theme.sp
        self._prose(f, "hotkeys.intro").pack(fill="x")

        # Push-to-talk (#233): a conscious on/off choice, ahead of the presets. The
        # feature ships OFF and used to be reachable only by hand-writing
        # personal_settings.json, so nobody meeting the tool ever found it. It sits
        # first because it decides HOW you dictate, not which key does it -- but at
        # H2 like the presets: making it the tab's only H1 would rank it above the
        # hotkey scheme that governs every day. Shape follows the engine control:
        # heading, prose, a radio pair in a card, so both options are read rather
        # than a lone checkbox skimmed past.
        self._section(f, "hotkeys.ptt.heading", level="H2", pady=(sp(16), sp(8)))
        ptt_card = self._card(f)
        ptt_card.pack(fill="x")
        self._prose(ptt_card, "hotkeys.ptt.body", surface="Card.").pack(
            fill="x", pady=(0, sp(8)))
        # No `command`: nothing renders off this var, so _save reads it directly. A
        # programmatic .set() fires no command either -- the property the engine
        # radios rely on for the D-002 byte-identity of an untouched save.
        self.ptt_var = tk.StringVar(value="on" if self._ptt_enabled_loaded else "off")
        for value, key in (("off", "hotkeys.ptt.off"), ("on", "hotkeys.ptt.on")):
            rb = ttk.Radiobutton(ptt_card, style="Card.TRadiobutton",
                                 value=value, variable=self.ptt_var)
            self._reg(rb, key)
            rb.pack(anchor="w")
        self._prose(ptt_card, "hotkeys.ptt.fine", surface="Card.Small.").pack(
            fill="x", pady=(sp(8), 0))

        # Presets: a heading (the tab used to jump straight from prose into the
        # boxes) then the two cards STACKED (#155 §4.4 -- side by side inside the
        # capped column squeezed the F-key card's text and its button until they
        # clipped). Stacked, both texts read normally and each button sits under
        # its own card.
        self._section(f, "hotkeys.presets.heading", level="H2", pady=(sp(20), sp(8)))
        prow = ttk.Frame(f)
        prow.pack(fill="x")
        self._build_preset_card(prow, "ctrl_alt", "hotkeys.preset.ctrl_alt.title",
                                "hotkeys.preset.ctrl_alt.body")
        self._build_preset_card(prow, "fkeys", "hotkeys.preset.fkeys.title",
                                "hotkeys.preset.fkeys.body",
                                caveat_key="hotkeys.preset.fkeys.caveat")

        self._section(f, "hotkeys.custom.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "hotkeys.custom.body").pack(fill="x", pady=(sp(2), sp(4)))

        # The advisory that is left after #335 (#178): the tool's own combos are
        # capturable now, combos owned by OTHER applications still are not. With the
        # {exit_key} sentence gone the text is static, so it re-renders through the
        # normal registry instead of by hand (its own attribute -- never overwrite
        # capture_lbl below).
        self.capture_limit_lbl = self._prose(f, "hotkeys.capture_limit", surface="Muted.")
        self.capture_limit_lbl.pack(fill="x", pady=(0, sp(8)))

        # A tip, not a restriction notice (#316, D-022): a mouse button reaches
        # Thoughtborne through the user's own mouse software. Its place is inside this
        # section (#320, the maintainer's call): after the capture advisory, before the
        # table of actions -- the reader here is choosing combos of their own, and a
        # mouse button is one more way to fire one. Card-shaped like the presets but
        # deliberately headless -- the title line is regular card text, so the box reads
        # as an aside within the section rather than a section of its own. The margins
        # stay small for the same reason: part of the block, not a break in it.
        tip = self._card(f)
        tip.pack(fill="x", pady=(0, sp(12)))
        self._prose(tip, "hotkeys.mouse.title", surface="Card.").pack(
            fill="x", pady=(0, sp(4)))
        self._prose(tip, "hotkeys.mouse.body", surface="Card.Muted.").pack(fill="x")
        self._link(tip, "hotkeys.mouse.link", "url.mouse_hotkeys", bg=CARD).pack(
            anchor="w", pady=(sp(8), 0))

        grid = ttk.Frame(f)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        # A named-column header row (#155): the three columns were unlabelled. It
        # is grid row 0, so the action rows below start at row 1.
        ha = ttk.Label(grid, style="Small.TLabel")
        self._reg(ha, "hotkeys.col.action")
        ha.grid(row=0, column=0, sticky="w", padx=(0, sp(8)), pady=(0, sp(3)))
        hc = ttk.Label(grid, style="Small.TLabel")
        self._reg(hc, "hotkeys.col.combo")
        hc.grid(row=0, column=1, sticky="w", padx=sp(8), pady=(0, sp(3)))
        for r, name in enumerate(config.DEFAULT_HOTKEYS, start=1):
            al = ttk.Label(grid)
            self._reg(al, f"action.{name}")
            al.grid(row=r, column=0, sticky="w", padx=(0, sp(8)), pady=sp(3))
            # A key chip: kept a tk.Label (it carries dynamic colour + focus), given
            # a bordered, card-tinted box and the bold chip font. The box is set once
            # here and never touched again; _render_combo_label only swaps text +
            # foreground + font (armed drops to the regular weight), so the chip look
            # survives every re-render and the armed/LINK_COLOR state still works.
            cl = tk.Label(grid, anchor="w", foreground=TEXT_COLOR, takefocus=True,
                          background=CARD, relief="solid", borderwidth=1,
                          padx=sp(8), pady=sp(2), font=self.theme.chip_font)
            cl.grid(row=r, column=1, sticky="w", padx=sp(8), pady=sp(3))
            cl.bind("<KeyPress>", lambda e, n=name: self._on_capture_key(e, n))
            cl.bind("<Escape>", lambda e, n=name: self._on_capture_escape(e, n))
            cl.bind("<FocusOut>", lambda e, n=name: self._on_capture_focusout(e, n))
            self._combo_labels[name] = cl
            cb = ttk.Button(grid, command=lambda n=name: self._arm(n))
            self._reg(cb, "btn.change_key")
            cb.grid(row=r, column=2, sticky="e", pady=sp(3))

        # capture_lbl carries the amber capture feedback (unbindable / need-modifier /
        # invalid / collision) -- the longest single lines on the tab. Wrap it to its
        # own width like _prose so a long German message reflows instead of running
        # past the capped content column (#155).
        self.capture_lbl = ttk.Label(f, foreground=AMBER, justify="left")
        self.capture_lbl.pack(fill="x", pady=(sp(8), sp(2)))
        self._register_wrap(self.capture_lbl)
        return outer

    def _build_preset_card(self, parent, which, title_key, body_key, caveat_key=None):
        # Stacked cards (#155): the title is the card's H2, then the body, an
        # optional caveat (the F-key preset's IDE-debug warning, a caveat that now
        # looks like one), then the apply button under its own card.
        sp = self.theme.sp
        card = self._card(parent, title_key)
        card.pack(side="top", fill="x", pady=(0, sp(8)))
        self._prose(card, body_key, surface="Card.").pack(fill="x")
        if caveat_key:
            self._prose(card, caveat_key, surface="Card.Small.").pack(
                fill="x", pady=(sp(6), 0))
        btn = ttk.Button(card, style="Card.TButton",
                         command=lambda w=which: self._apply_preset(w))
        self._reg(btn, "btn.use_preset")
        btn.pack(anchor="w", pady=(sp(10), 0))

    def _apply_preset(self, which):
        self.hotkeys_state = (settings_io.preset_ctrl_alt() if which == "ctrl_alt"
                              else settings_io.preset_fkeys())
        self._disarm()
        self._render_hotkey_grid()
        self._render_engine_control()
        self._render_done_page()
        self._render_welcome_page()

    # combo prettifier (display only; storage stays canonical lowercase)
    def _pretty_combo(self, value):
        # format_combo is the one display formatter (#275); hotkeys_state is
        # canonical, having come through apply_hotkey_overrides, so capitalizing
        # per part is the whole grammar -- 'ctrl+alt+f10' -> 'Ctrl+Alt+F10'.
        return format_combo(value)

    def _render_combo_label(self, name):
        # A re-render sets only text + foreground + font; the chip's box (card tint,
        # border, padding -- set once at creation) is never touched here, so the chip
        # look survives every re-render and the armed/disarmed switch (#155). Armed
        # drops to the regular body font: the capture prompt is prose, not a key, so
        # the lighter weight both reads right and keeps the longer German prompt
        # inside the capped hotkey grid instead of clipping the chip's right edge.
        lbl = self._combo_labels[name]
        if self._armed == name:
            lbl.config(text=strings.t("capture.prompt", self.lang),
                       foreground=LINK_COLOR, font=self.theme.body_font)
        else:
            lbl.config(text=self._pretty_combo(self.hotkeys_state[name]),
                       foreground=TEXT_COLOR, font=self.theme.chip_font)

    def _render_hotkey_grid(self):
        for name in self._combo_labels:
            self._render_combo_label(name)

    # capture widget interaction
    def _arm(self, name):
        """Start a capture (#335): have the running tool release its global hotkeys
        first, and only arm once it confirms.

        That order is the whole design. The prompt must not promise what does not
        hold yet, so nothing visible changes while we wait -- typically 0.1 to 0.3
        seconds, the tool's poll plus ours. Two situations skip the handshake and arm
        at once, each behaving exactly as it did before #335: no tool is running (so
        nobody is holding the combo anyway), or the request cannot even be written.
        """
        if self._armed is not None and self._armed != name:
            self._disarm()
        self._arm_wait_gen += 1
        gen = self._arm_wait_gen
        if not restart_signal.tool_is_running():
            self._complete_arm(name)
            return
        request = restart_signal.suspend_request_path(config.SCRIPT_DIR)
        ack = restart_signal.suspend_ack_path(config.SCRIPT_DIR)
        if not restart_signal.request_hotkeys_suspend(request):
            self._complete_arm(name)
            return
        deadline = time.monotonic() + restart_signal.SUSPEND_ACK_WAIT_SECONDS

        def _poll():
            if gen != self._arm_wait_gen:
                return      # retired: another row was armed, or this one disarmed
            if restart_signal.signal_present(ack):
                # While the tool runs, that file existing means the hotkeys ARE
                # released -- the tool removes it before it registers a single one
                # again, so an ACK still standing from the capture right before this
                # one is a fact too, not a stale promise. Which is why reassigning
                # several combos in a row needs no fresh cycle each time.
                self._complete_arm(name)
                return
            if time.monotonic() >= deadline:
                # Give up quietly. Take the request back so the tool registers again
                # at its next poll -- nothing else would, the release holds for as long
                # as the request stands (D-031) -- and stay disarmed: no dialog,
                # because the remedy is to click Change again, and the field simply not
                # arming says that better than a message box. The log carries the
                # trace. Capturing a combo the tool does NOT hold
                # still works from here, exactly as it did before #335.
                restart_signal.clear_signal(request)
                settings_visibility.append_log_line(
                    config.LOG_FILE, settings_visibility.format_settings_line(
                        time.strftime("%Y-%m-%d %H:%M:%S"), "capture",
                        "the tool did not confirm the hotkey release -- not armed"))
                return
            self.root.after(restart_signal.SUSPEND_POLL_INTERVAL_MS, _poll)

        _poll()

    def _complete_arm(self, name):
        """Arm the row for real: from here the next keypress is the new combo."""
        self._armed = name
        self.capture_lbl.config(text="")
        self._render_combo_label(name)
        self._combo_labels[name].focus_set()

    def _disarm(self):
        # The one chokepoint of every way a capture ends -- key captured, Esc, focus
        # lost, a preset applied, another row armed. Withdrawing the #335 request is
        # the first thing done here, before any widget work, so a disarm during a
        # teardown still gets the file off disk with half-dead widgets around it.
        # clear_signal never raises and is a no-op when there is no file, so all those
        # callers may call it blind; the bump retires a wait still in flight.
        self._arm_wait_gen += 1
        restart_signal.clear_signal(
            restart_signal.suspend_request_path(config.SCRIPT_DIR))
        prev = self._armed
        self._armed = None
        if prev is not None and prev in self._combo_labels:
            self._render_combo_label(prev)

    def _on_capture_escape(self, event, name):
        if self._armed == name:
            self.capture_lbl.config(text="")
            self._disarm()
        return "break"

    def _on_capture_focusout(self, event, name):
        # Focus left an armed row (clicked elsewhere): treat like Esc, no save.
        if self._armed == name:
            self._disarm()

    def _on_capture_key(self, event, name):
        if self._armed != name:
            return
        combo = settings_io.decode_key_event(event.state, event.keycode)
        if combo is None:
            if event.keycode in settings_io.MODIFIER_VKS:
                return "break"   # a bare modifier is down: stay armed, silently
            self.capture_lbl.config(text=strings.t("capture.unbindable", self.lang))
            return "break"

        # No modifier guard (#325): any supported key binds bare, in both lanes
        # -- a deliberate maintainer call. A globally stolen bare letter is the
        # user's to notice and undo; this window stays reachable by its hotkey.
        ok, msg = settings_io.validate_combo(combo)
        if not ok:
            self.capture_lbl.config(
                text=strings.t("capture.invalid", self.lang).format(detail=msg))
            return "break"

        # Collision: build the candidate state and let apply_hotkey_overrides --
        # the runtime acceptance authority -- judge it.
        candidate = copy.deepcopy(self.hotkeys_state)
        candidate[name] = combo
        diff = settings_io.hotkeys_diff_vs_default(candidate, config.DEFAULT_HOTKEYS)
        _eff, warns = config.apply_hotkey_overrides(config.DEFAULT_HOTKEYS, diff)
        if warns:
            holder = self._collision_holder(name, combo)
            holder_disp = strings.t(f"action.{holder}", self.lang) if holder else combo
            self.capture_lbl.config(
                text=strings.t("capture.collision", self.lang).format(action=holder_disp))
            self._disarm()
            return "break"

        self.hotkeys_state[name] = candidate[name]
        # D-029: when this assignment just formed the toggle pair, say so on the
        # same label the capture verdicts use -- the table below now legitimately
        # shows one combo twice, and only the acceptance authority's own result
        # (_eff) decides that it is a pair.
        partner = config.toggle_stop_action(_eff)
        if partner is not None and name in ('start_recording', partner):
            self.capture_lbl.config(text=strings.t("capture.toggle_pair", self.lang))
        else:
            self.capture_lbl.config(text="")
        self._disarm()
        self._render_engine_control()
        self._render_done_page()
        self._render_welcome_page()
        return "break"

    def _collision_holder(self, name, combo):
        """The other action whose binding shares combo's canonical form (display
        aid only). apply_hotkey_overrides stays the acceptance authority."""
        try:
            target = parse_hotkey_lexical(combo)
        except Exception:
            return None
        for action, value in self.hotkeys_state.items():
            if action == name:
                continue
            try:
                if parse_hotkey_lexical(value) == target:
                    return action
            except Exception:
                continue
        return None

    # ---- behavior tab ----
    def _build_behavior_tab(self):
        outer, f = self._scrollable_tab()
        sp = self.theme.sp
        self._section(f, "behavior.engine.heading", level="H1")
        self._prose(f, "behavior.engine.body").pack(fill="x", pady=(sp(2), sp(6)))

        # Two-mode engine control (#198): remember-mode (start on the remembered
        # engine, shown read-only) vs fixed-mode (a defaults.api pin). A shared
        # StringVar drives the mode radio pair. The fixed picker is a radio per engine
        # (#201's widget, replacing the #198 combobox): every engine stays visible
        # so the user learns they exist, and each is always selectable -- the
        # picker is key-agnostic (D-028). #155 keeps the whole control in a card.
        card = self._card(f)
        card.pack(fill="x")
        remember_rb = ttk.Radiobutton(card, style="Card.TRadiobutton", value="remember",
                                      variable=self.mode_var, command=self._on_mode)
        self._reg(remember_rb, "behavior.engine.mode.remember")
        remember_rb.pack(anchor="w")
        # The read-only engine remember-mode will start on -- a format string
        # ({engine}), so NOT _reg-istered; _render_engine_control fills it by hand.
        self.remember_lbl = self._prose_dyn(card, surface="Card.Muted.")
        self.remember_lbl.pack(fill="x", padx=(sp(24), 0), pady=(0, sp(6)))

        fixed_rb = ttk.Radiobutton(card, style="Card.TRadiobutton", value="fixed",
                                  variable=self.mode_var, command=self._on_mode)
        self._reg(fixed_rb, "behavior.engine.mode.fixed")
        fixed_rb.pack(anchor="w")
        # One radio per engine. The label (engine name + descriptor) is language-
        # dependent and composed from two sources, so _render_engine_control builds it
        # by hand rather than _reg-istering a single key here. engine_var holds the
        # selected engine id; a programmatic .set() fires no command, so RENDERING the
        # selection is never a user pick, which is the basis of the D-002
        # byte-identity of an untouched save.
        self.engine_var = tk.StringVar(value=config.AVAILABLE_APIS[self.engine_index])
        self._engine_radios = {}
        # Each engine's own hotkey stands below its radio (#355), as a label of its own:
        # it works in either mode, so it must not grey out with the radios.
        self._engine_key_lbls = {}
        for a in config.AVAILABLE_APIS:
            rb = ttk.Radiobutton(card, style="Card.TRadiobutton", value=a,
                                 variable=self.engine_var, command=self._on_engine)
            rb.pack(anchor="w", padx=(sp(24), 0), pady=(sp(1), 0))
            self._engine_radios[a] = rb
            lbl = self._prose_dyn(card, surface="Card.Muted.")
            lbl.pack(fill="x", padx=(sp(48), 0), pady=(0, sp(4)))
            self._engine_key_lbls[a] = lbl

        # What the tool says of its own accord (D-035, D-037).
        self._section(f, "behavior.notices.heading", level="H2", pady=(sp(28), sp(8)))
        card = self._card(f)
        card.pack(fill="x")
        self._switch(card, "sounds.microphone_alarm",
                     "behavior.notices.mic", "behavior.notices.mic.note")
        self._switch(card, "updates.check",
                     "behavior.notices.release", "behavior.notices.release.note")

        # People look for autostart on this tab, so it comes right after the controls (#185).
        self._section(f, "behavior.autostart.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "behavior.autostart.body").pack(fill="x", pady=(sp(2), sp(4)))
        self._prose(f, "behavior.autostart.body2", surface="Muted.").pack(
            fill="x", pady=(0, sp(4)))
        self._prose(f, "behavior.autostart.body3", surface="Muted.").pack(
            fill="x", pady=(0, sp(4)))
        self._link(f, "behavior.autostart.link", "url.autostart").pack(anchor="w")

        # The 12-line tray wall is split into three digestible blocks (#155); the
        # third is the honest-limits caveat, so it is muted.
        self._section(f, "behavior.tray.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "behavior.tray.body").pack(fill="x", pady=(sp(2), sp(4)))
        self._prose(f, "behavior.tray.body2").pack(fill="x", pady=(0, sp(4)))
        self._prose(f, "behavior.tray.body3", surface="Muted.").pack(fill="x", pady=(0, sp(6)))
        tbtn = ttk.Button(f, command=self._open_terminal)
        self._reg(tbtn, "btn.open_terminal")
        tbtn.pack(anchor="w")

        self._section(f, "behavior.admin.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "behavior.admin.body").pack(fill="x", pady=(sp(2), sp(4)))
        self._link(f, "behavior.admin.link", "url.admin_recipe").pack(anchor="w")
        return outer

    # ---- machine room tab ----
    def _build_machine_tab(self):
        # The reference page about the installation itself (#281): the version, the
        # folder and the two files in it that are the user's, the vocabulary pointer
        # that used to sit on the Behavior tab, the update route, the license. The
        # order is where you are -> what of it is yours -> the one thing you do with
        # it -> the way back -> how you get a newer one -> the legal footnote. Static
        # text plus two local actions: no network call of any kind lives here (the
        # check for a newer release is the tool's, at its start, D-037). Built in BOTH
        # modes like every other page, so the tab count never forks _TAB_KEYS -- hence
        # prose that also reads for a first-run newcomer.
        outer, f = self._scrollable_tab()
        sp = self.theme.sp

        self._section(f, "machine.install.heading", level="H1")
        # The version line is a format string ({version}) -> _prose_dyn, filled by
        # _render_machine_page. Built unconditionally so render_all always finds it,
        # packed only when the version could be read: an unreadable pyproject.toml
        # shows NOTHING here rather than "None" (config.read_version is fail-open,
        # and VERSION_DISPLAY is None exactly then).
        self.machine_version_lbl = self._prose_dyn(f)
        if config.VERSION_DISPLAY:
            self.machine_version_lbl.pack(fill="x", pady=(sp(2), sp(6)))

        self._prose(f, "machine.folder.body").pack(fill="x", pady=(0, sp(4)))
        # The install path itself: not translatable, so _prose_dyn rather than _prose
        # (render_all must not t() it) -- but it wraps like every other label, and Tk
        # breaks an over-long path mid-token, so even a pathological folder name
        # cannot widen the page.
        path_lbl = self._prose_dyn(f, surface="Muted.")
        path_lbl.config(text=str(config.SCRIPT_DIR))
        path_lbl.pack(fill="x", pady=(0, sp(6)))
        fbtn = ttk.Button(f, command=self._open_install_folder)
        self._reg(fbtn, "btn.open_folder")
        fbtn.pack(anchor="w")

        self._section(f, "machine.files.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "machine.files.body").pack(fill="x", pady=(sp(2), sp(4)))
        self._prose(f, "machine.files.body2", surface="Muted.").pack(fill="x")

        # Moved here from the Behavior tab (#281, #178): it is about
        # personal_settings.json, which the paragraph above has just introduced.
        # Names only the section + file, so it never depends on wording the example
        # file may add.
        self._section(f, "machine.vocab.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "machine.vocab.body", surface="Muted.").pack(fill="x", pady=(sp(2), 0))

        # The way back (#282), under the two files it rewrites and the vocabulary
        # pointer into one of them. Settings mode only: a first run has nothing to
        # reset, and the wizard is where an unsaved API key sits in a field -- the
        # reset never writes .env, so the restart it triggers would drop it. The TAB
        # itself is still built in both modes, so the #281 rule that the tab list must
        # not fork stays intact.
        if not self.first_run:
            self._section(f, "machine.reset.heading", level="H2", pady=(sp(28), 0))
            self._prose(f, "machine.reset.body").pack(fill="x", pady=(sp(2), sp(4)))
            self._prose(f, "machine.reset.body2", surface="Muted.").pack(
                fill="x", pady=(0, sp(6)))
            self.reset_btn = ttk.Button(f, command=self._reset_to_defaults)
            self._reg(self.reset_btn, "btn.reset_defaults")
            self.reset_btn.pack(anchor="w")

        self._section(f, "machine.update.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "machine.update.body").pack(fill="x", pady=(sp(2), sp(4)))
        self._prose(f, "machine.update.body2", surface="Muted.").pack(fill="x", pady=(0, sp(6)))
        # The site carries the install command, not this tab: it is the one place
        # that can change if the command ever does.
        self._link(f, "machine.update.link", "url.update").pack(anchor="w")

        self._section(f, "machine.license.heading", level="H2", pady=(sp(28), 0))
        self._prose(f, "machine.license.body").pack(fill="x", pady=(sp(2), sp(6)))
        self._link(f, "machine.license.link", "url.license").pack(anchor="w")
        return outer

    def _render_machine_page(self):
        # The version line, from config.VERSION_DISPLAY -- the very string the console
        # masthead is handed (#297, #302), so both surfaces answer "which version is
        # this" out of one fact and one procedure rather than two. A format string, so
        # it is not _reg-istered and render_all would otherwise leave it in the old
        # language (or blind-t() it into a raw '{version}'). Never filled when the
        # version could not be read; the label is then unpacked as well.
        if config.VERSION_DISPLAY:
            self.machine_version_lbl.config(
                text=strings.t("machine.version.body", self.lang).format(
                    version=config.VERSION_DISPLAY))

    # ---- done / closing tab ----
    def _build_done_tab(self):
        # The closing / reference page (#178): teaches the dictation loop and the
        # live-configured control keys. Built in BOTH modes (a full tab in settings
        # mode too, so the tab count never forks _TAB_KEYS); the heading adapts and
        # the farewell line is first-run only.
        outer, f = self._scrollable_tab()
        sp = self.theme.sp
        self._section(
            f, "done.heading.firstrun" if self.first_run else "done.heading.settings",
            level="H1")

        # The loop sentence is the single most important line in the app, so it sits
        # in a card as the page's subject (#155). Dynamic (format-string) lines --
        # rendered from the live hotkey combos in _render_done_page, so they are NOT
        # registered for blind re-render.
        loop_card = self._card(f)
        loop_card.pack(fill="x", pady=(sp(6), sp(12)))
        self.done_loop_lbl = self._prose_dyn(loop_card, surface="Card.")
        self.done_loop_lbl.pack(fill="x")
        self.done_controls_lbl = self._prose_dyn(f, surface="Muted.")
        self.done_controls_lbl.pack(fill="x", pady=(0, sp(12)))

        # Static reference (both modes): starting the tool by a shortcut key.
        self._prose(f, "done.startkey.body", surface="Muted.").pack(fill="x", pady=(0, sp(12)))

        if self.first_run:                # the farewell belongs to the wizard only
            self._prose(f, "done.threewindow.body", surface="Muted.").pack(fill="x")
        return outer

    def _render_done_page(self):
        # The loop + control keys, from the LIVE hotkey state (never the shipped
        # defaults) -- called wherever hotkeys_state changes so a preset/rebind shows
        # here at once. The {…} placeholders are DE/EN-parity-guarded in the test.
        start = self._pretty_combo(self.hotkeys_state["start_recording"])
        stop = self._pretty_combo(self.hotkeys_state["stop_recording_clipboard"])
        ex = self._pretty_combo(self.hotkeys_state["exit_program"])
        gear = self._pretty_combo(self.hotkeys_state["open_settings"])
        self.done_loop_lbl.config(
            text=strings.t("done.loop.body", self.lang).format(start=start, stop=stop))
        self.done_controls_lbl.config(
            text=strings.t("done.controls.body", self.lang).format(
                exit_key=ex, settings_key=gear))

    def _render_welcome_page(self):
        # The welcome loop teaser from the LIVE hotkey state -- same {start}/{stop}
        # contract as _render_done_page, wired at the same three sites, so a
        # preset/rebind shows here at once. Pin-guarded in the test.
        start = self._pretty_combo(self.hotkeys_state["start_recording"])
        stop = self._pretty_combo(self.hotkeys_state["stop_recording_clipboard"])
        self.welcome_loop_lbl.config(
            text=strings.t("welcome.loop.body", self.lang).format(start=start, stop=stop))

    def _render_engine_control(self):
        # Each engine radio: (re)compose its label + descriptor for the current
        # language, then set its state. Enabled iff fixed-mode -- the engine list is
        # the "always start with" radio's own argument, so mode pair and list are one
        # composite control and the list is inactive as a whole in remember-mode --
        # and never by key state: the picker is key-agnostic (D-028). A pin on an
        # engine without a key is the user's call; the next start resolves it through
        # the carousel (#40/#200), which is why the window needs no guard of its own.
        # Setting engine_var shows the current selection; a programmatic set fires no
        # command, so this never counts as a user pick (D-002): engine_index stays
        # untouched, so an untouched save still writes byte-identically.
        mode_fixed = self.mode_var.get() == "fixed"
        for a in config.AVAILABLE_APIS:
            rb = self._engine_radios[a]
            rb.config(text=f"{config.API_DISPLAY[a]['label']} — "
                           f"{strings.t('engine.desc.' + a, self.lang)}")
            rb.state(["!disabled"] if mode_fixed else ["disabled"])
        for action, a in config.ENGINE_ACTIONS.items():
            self._engine_key_lbls[a].config(
                text=self._pretty_combo(self.hotkeys_state[action]))
        self.engine_var.set(config.AVAILABLE_APIS[self.engine_index])

        # The remember label names the engine remember-mode will start on: the real
        # memory when one exists, else the built-in default under the "no
        # switch recorded yet" wording. Read-only -- the settings app never writes the
        # memory (D-028 retired its one write lane, the #178 wizard preselect).
        disp = config.API_DISPLAY[self._remember_display_api]["label"]
        if self._has_memory:
            key = "behavior.engine.remember.current"
        else:
            key = "behavior.engine.remember.none"
        self.remember_lbl.config(text=strings.t(key, self.lang).format(engine=disp))

    def _on_engine(self):
        # A command callback (no event arg): only reachable by clicking an ENABLED
        # radio -- in remember-mode the radios are disabled and ignore the click.
        # Track selection by index into AVAILABLE_APIS.
        self.engine_index = config.AVAILABLE_APIS.index(self.engine_var.get())

    def _on_mode(self):
        # Re-render so the engine radios enable/disable with the mode. A mode switch
        # never moves the selection itself (D-028 retired #207's keyed-engine
        # auto-move): what "always start with" pins is the engine the list shows,
        # keyed or not.
        self._render_engine_control()

    def _open_install_folder(self):
        # The install folder in Explorer (#281) -- the tool's own Ctrl+Alt+6 pattern
        # (thoughtborne.on_open_history), minus the mkdir: SCRIPT_DIR is where this
        # module lives, so it always exists. Broad guard on purpose: os.startfile is
        # Windows-only and does not even exist elsewhere (an AttributeError, not an
        # OSError), and the off-Windows ladder builds and drives this page. No dialog
        # on failure -- the path stands next to the button, so a click that cannot
        # reach Explorer still leaves the user with the answer.
        try:
            os.startfile(str(config.SCRIPT_DIR))
        except Exception as e:
            settings_visibility.append_log_line(
                config.LOG_FILE, settings_visibility.format_settings_line(
                    time.strftime("%Y-%m-%d %H:%M:%S"), "open-folder",
                    f"could not open {config.SCRIPT_DIR}: {e}"))

    def _open_terminal(self):
        # No documented wt.exe flag opens the settings pane directly (web re-checked
        # 2026-07); launch the window and let behavior.tray.body tell the user to
        # press Ctrl+,. The app NEVER touches Terminal's settings.json (F4, D-002).
        try:
            subprocess.Popen(["wt.exe"])
        except Exception:
            messagebox.showinfo(strings.t("behavior.tray.heading", self.lang),
                                strings.t("behavior.tray.no_wt", self.lang))

    # ------------------------------------------------------------- language / rail
    def _on_lang(self):
        new = self.lang_var.get()
        if new == self.lang:
            return
        self.lang = new
        self.render_all()
        self._persist_language()   # D-014: a toggle self-persists at once

    def _persist_language(self):
        # A language toggle self-persists immediately (D-014): with no unsaved-changes
        # guard, Cancel/[X] just close, so a toggle not written now would be lost. A
        # narrow ui.language-only surgical write -- hotkeys/defaults/unmanaged blocks
        # stay exactly as found, so a session that only ever toggles the language leaves
        # every other block byte-identical. Gated since #239: over a file it cannot
        # carry (corrupt or undecodable -- one warning class since D-026)
        # write_ui_language is a byte-identical no-op instead of skeletoning over
        # hand-written blocks -- rewriting such a file, backup included, belongs to
        # the deliberate actions alone (D-026). One rule for both modes: the language
        # radios live in the shared header, so this fires in the wizard and the everyday
        # dialog alike. Best-effort -- a gated or failed write costs only the remembered
        # display language, never the settings, so it stays silent rather than raising an
        # error dialog on every toggle (mirrors engine_memory.write_last_engine's stance).
        try:
            settings_io.write_ui_language(
                config.SCRIPT_DIR / "personal_settings.json", self.lang,
                example_path=config.SCRIPT_DIR / "personal_settings.example.json")
        except Exception:
            pass

    def _has_any_key(self):
        """True iff a key field is filled -- the state the window SHOWS, which since
        #328 is also the state a save leaves behind (D-026: the fields display the
        stored keys, so clearing one removes it). The predicate behind the pre-save
        no-key warning in _save -- a check of the save GESTURE itself (D-028), which
        is why clearing the last key now meets the confirmation that guards saving
        without one. It no longer reaches the rail: since #271 every save restarts,
        keyed or not (D-014), so there is no label left for a key to decide."""
        return any(var.get().strip() for var in self._key_vars.values())

    def _live_env(self):
        """Every managed key field as an {ENV_VAR: value} dict (_PROVIDERS names those
        vars): the live half of the save's difference rule in _env_save_updates below,
        against the load-time _stored_env snapshot. All of them, always: a managed key
        missing here reads as a cleared field and is deleted from .env."""
        return {_PROVIDERS[p][0]: var.get() for p, var in self._key_vars.items()}

    def _env_save_updates(self):
        """What THIS save has to say about `.env`, as the difference between the live
        fields and the state the window was loaded and shown with (#328, D-026):
        a filled-and-changed field writes, a cleared one deletes its key line, an
        untouched one says nothing at all -- including the two empties that are no
        gesture, a never-filled wizard field and fields left empty because the file
        could not be read. settings_io.resolve_env_save_updates carries the rule and
        the reasoning.

        The one expression both the #291 pre-flight and write_env are handed: the
        pre-flight only probes `.env` when this save would actually touch it, so the
        two have to be the same expression or the probe decides about a different save
        than the write performs. test_settings_io.check_readfail_wiring pins that the
        two call sites still say the same thing, so a change that leaves one behind
        fails the ladder."""
        return settings_io.resolve_env_save_updates(self._live_env(),
                                                    self._stored_env)

    def update_rail(self, event=None):
        """Recompute the first-run rail. Settings mode is static (a no-op) but the
        binding stays wired so there is one code path, not scattered mode forks."""
        if self._restarting:
            return    # #202: keep the frozen "Restarting…"/disabled rail during the
                      # restart wait -- a tab change must not re-enable Back or relabel
        if not self.first_run:
            return
        idx = self.notebook.index("current")
        last = len(self._tab_frames) - 1
        self.back_btn.config(state="disabled" if idx == 0 else "normal")
        if idx < last:
            key = "btn.next"
        else:
            # The last tab's button IS the save button, and every save restarts (#271,
            # D-014) -- keyed or keyless. The tool is always running when the wizard is
            # open (#223/D-014: the keyless #200 shop window spawned this very wizard),
            # so no liveness probe either.
            key = "btn.save_restart"
        self.next_btn.config(text=strings.t(key, self.lang))

    # ---------------------------------------------------------- per-tab scrolling
    def _on_tab_changed(self, event=None):
        # The <<NotebookTabChanged>> handler (#180): keep the rail behaviour, then make
        # the newly visible tab's canvas the wheel/key scroll target and open it at the
        # top (never mid-scroll after a shrink).
        self.update_rail(event)
        idx = self.notebook.index("current")
        if 0 <= idx < len(self._tab_canvases):
            self._active_canvas = self._tab_canvases[idx]
            self._active_canvas.yview_moveto(0.0)
            self._wheel_accum = 0     # no leftover delta carries across tabs

    def _overflows(self, c):
        bbox = c.bbox("all")
        return bool(bbox) and bbox[3] > c.winfo_height()

    def _entry_has_focus(self):
        # True when the keyboard focus sits in a text entry (the key fields).
        # Home/End must then move the caret, not double as a scroll. The engine picker
        # is a radio list since #201 (not an Entry subclass), so focus on it correctly
        # returns False here. focus_get can raise mid-teardown -- guard it.
        try:
            return isinstance(self.root.focus_get(), (tk.Entry, ttk.Entry))
        except Exception:
            return False

    def _on_mousewheel(self, event):
        # A modal dialog / open dropdown holds a grab; leave its own wheel handling
        # alone and never scroll the (hidden) main content underneath it.
        if self.root.grab_current() is not None:
            return
        c = self._active_canvas
        if c is not None and self._overflows(c):
            # Bank the delta and spend it in whole 120-notches: truncating each
            # event to int(delta / 120) drops the sub-120 deltas that precision
            # touchpads send, stalling slow two-finger scrolls. A classic mouse
            # (delta == +-120) still moves exactly one unit per notch.
            self._wheel_accum += event.delta
            steps = int(self._wheel_accum / 120)
            if steps:
                self._wheel_accum -= steps * 120
                c.yview_scroll(-steps, "units")

    def _on_scroll_key(self, event):
        if self.root.grab_current() is not None:
            return
        c = self._active_canvas
        if c is None or not self._overflows(c):
            return
        k = event.keysym
        # Home/End in a focused Entry belong to the caret; PageUp/PageDown are inert in
        # a single-line Entry, so they always scroll -- which keeps top/bottom reachable
        # by keyboard even while a key field has focus.
        if k in ("Home", "End") and self._entry_has_focus():
            return
        if k == "Prior":
            c.yview_scroll(-1, "pages")
        elif k == "Next":
            c.yview_scroll(1, "pages")
        elif k == "Home":
            c.yview_moveto(0.0)
        elif k == "End":
            c.yview_moveto(1.0)

    def _on_back(self):
        idx = self.notebook.index("current")
        if idx > 0:
            self.notebook.select(idx - 1)

    def _on_next(self):
        idx = self.notebook.index("current")
        last = len(self._tab_frames) - 1
        if idx < last:
            self.notebook.select(idx + 1)
        else:
            self._save()

    def _render_rail(self):
        if self._restarting:
            return    # #202: a language toggle mid-wait must not repaint the frozen rail
        if self.first_run:
            self.back_btn.config(text=strings.t("btn.back", self.lang))
            self.update_rail()
        else:
            # Every save restarts (#271, D-014), so the label is fixed -- and the tool
            # is always running when this window is open (#223/D-014), so no liveness
            # probe and nothing left to explain in a footer: with one truth about when
            # changes apply the footer is gone.
            self.save_btn.config(text=strings.t("btn.save_restart", self.lang))
            self.cancel_btn.config(text=strings.t("btn.cancel", self.lang))

    # ---------------------------------------------------------------- render_all
    def render_all(self):
        """Re-apply every string for the current language. Static text via the
        registries; dynamic widgets re-render from their semantic state."""
        for widget, key in self._text_widgets:
            try:
                widget.config(text=strings.t(key, self.lang))
            except tk.TclError:
                pass
        for widget, text_key, _url_key in self._link_widgets:
            widget.config(text=strings.t(text_key, self.lang))
        for i, key in enumerate(_TAB_KEYS):
            self.notebook.tab(i, text=strings.t(key, self.lang))
        for provider in _PROVIDERS:
            self._render_reveal_btn(provider)
            self._render_indicator(provider)
        self._render_engine_control()
        self._render_hotkey_grid()
        self._render_done_page()
        self._render_welcome_page()
        self._render_machine_page()
        self._render_rail()
        self.root.title(strings.t(
            "app.title.firstrun" if self.first_run else "app.title.settings", self.lang))

    # ------------------------------------------------------------- save / restart
    def _log_backup(self, backup, losses):
        """The D-026 log duty of the two deliberate writes: the window says nothing
        about file health, the log does. One `[SETTINGS] backup:` line per save
        that could not carry the found personal_settings.json fully -- where the
        old bytes went (the backup's name) and why one was owed (the losses; the
        vanished-race case says so instead). No line for a healthy save (noise),
        and best-effort like every log write (append_log_line never raises)."""
        if not losses:
            return
        if backup is not None:
            body = f"personal_settings.json -> {backup.name} ({'; '.join(losses)})"
        else:
            body = ("personal_settings.json vanished between probe and rename; "
                    f"saved without backup ({'; '.join(losses)})")
        settings_visibility.append_log_line(
            config.LOG_FILE, settings_visibility.format_settings_line(
                time.strftime("%Y-%m-%d %H:%M:%S"), "backup", body))

    def _log_write_abort(self, tag, error):
        """The abort twin of _log_backup: a settings write that raised (a locked
        file, a failed backup rename, a failed atomic write -- in _save the .env
        write included) leaves a `save-abort` / `reset-abort` line beside the
        dialog, so a later log read can tell an aborted save from one that never
        happened (D-026)."""
        settings_visibility.append_log_line(
            config.LOG_FILE, settings_visibility.format_settings_line(
                time.strftime("%Y-%m-%d %H:%M:%S"), tag,
                f"settings write failed: {error}"))

    def _save(self):
        # Pre-save checks (order matters): the file pre-flight first, then no key at
        # all. A key is present iff a field shows one (_has_any_key) -- since #328 the
        # save stores exactly what the fields show, so clearing the last key is a
        # keyless save and meets the same confirmation.
        #
        # #291: settings_io.unreadable_save_target -- its docstring carries the why.
        # It runs HERE, ahead of both confirmations, because there is nothing to ask
        # about a save that cannot happen: the user would confirm and then be told it
        # did not take place. Since D-026 its personal_settings half fires only for
        # bytes that cannot be READ (locked) -- an undecodable or corrupt file is a
        # save that CAN happen, over the backup lane below.
        unreadable = settings_io.unreadable_save_target(
            env_path=config.SCRIPT_DIR / ".env",
            env_updates=self._env_save_updates(),
            ps_path=config.SCRIPT_DIR / "personal_settings.json")
        if unreadable is not None:
            path, err = unreadable
            messagebox.showerror(
                strings.t("dlg.readfail.title", self.lang),
                strings.t("dlg.readfail.body", self.lang).format(file=path.name)
                + "\n\n" + str(err))
            return
        if not self._has_any_key():
            # #294: "and none was found on this PC" is a claim about the .env, and it
            # is false when there IS one that merely cannot be read -- read_env
            # degrades a locked or non-UTF-8 file to {} exactly like a missing one, so
            # this branch cannot tell the two apart on its own. Ask the file HERE, at
            # the moment of the claim and with the pre-flight's own probe, so the two
            # can never disagree about the same save: the pre-flight passed .env over
            # precisely because fields that came up empty over a file nobody could
            # read carry no instruction, so this save writes nothing to it (#328).
            env_err = settings_io.env_read_failure(config.SCRIPT_DIR / ".env")
            if env_err is not None:
                title_key = "dlg.nokey.title_unreadable"
                body_key = "dlg.nokey.body_unreadable"
            else:
                title_key = "dlg.nokey.title"
                body_key = "dlg.nokey.body"
            if not messagebox.askyesno(strings.t(title_key, self.lang),
                                       strings.t(body_key, self.lang)):
                return

        # Engine field (#193/#198, D-008): derive the on-save signal from the two-mode
        # control in one pure, off-Windows-tested place. It is what defaults.api gets
        # -- None (leave as found) / REMOVE_API_PIN (drop the pin) / an id (write
        # verbatim, built-in default included, keyed or not -- D-028). The save writes
        # no engine memory: runtime_state.json records what the user switched to while
        # dictating, and this window never moves that.
        engine_now = config.AVAILABLE_APIS[self.engine_index]
        engine_loaded = config.AVAILABLE_APIS[self._engine_index_loaded]
        default_api_signal = settings_io.resolve_engine_save_signal(
            mode_now=self.mode_var.get(), mode_loaded=self._mode_loaded,
            engine_now=engine_now, engine_loaded=engine_loaded)
        # Push-to-talk (#233): None unless the toggle actually moved, so a save that
        # never touched it leaves the whole block -- comment, trigger, insert, the
        # three timings -- exactly as found (D-002). Pure and off-Windows tested, like
        # the engine signal above.
        ptt_signal = settings_io.resolve_ptt_save_signal(
            enabled_now=(self.ptt_var.get() == "on"),
            enabled_loaded=self._ptt_enabled_loaded)
        try:
            # _env_save_updates() is the same expression the pre-flight above probed
            # with, so the two can never speak about different update sets (#291).
            settings_io.write_env(
                config.SCRIPT_DIR / ".env", self._env_save_updates(),
                example_path=config.SCRIPT_DIR / ".env.example")
            backup, losses = settings_io.save_personal_settings(
                config.SCRIPT_DIR / "personal_settings.json",
                hotkeys_effective=self.hotkeys_state,
                default_api=default_api_signal,
                example_path=config.SCRIPT_DIR / "personal_settings.example.json",
                # language self-persists on toggle (D-014); the save never writes it --
                # ui_language=None leaves a healthy file's ui block exactly as found
                # (an invalid one the lane normalizes to the shown default, D-026,
                # which is the display-language default, D-033).
                ui_language=None,
                ui_language_default=strings.default_ui_language(),
                ptt_enabled=ptt_signal,
                switches={n: v.get() for n, v in self.switch_vars.items()})
        except Exception as e:
            # A write failure: the pre-flight above already caught the unreadable
            # target and named it (#291), so what is left here is the write itself --
            # a target that turned unreadable in between (the one race a probe
            # cannot close), or a D-026 backup rename that failed: no backup, no
            # overwrite, so the save aborts with the file still in place. Atomic
            # writes + abort-on-unreadable (CP1) mean no file is left half-written
            # or corrupted. .env is written before personal_settings.json, so a
            # failure of the second still leaves the first's (valid) update on
            # disk -- hence the message speaks of atomicity, not "nothing was
            # overwritten".
            self._log_write_abort("save-abort", e)
            messagebox.showerror(
                strings.t("dlg.savefail.title", self.lang),
                strings.t("dlg.savefail.body", self.lang) + "\n\n" + str(e))
            return
        self._log_backup(backup, losses)

        # Post-save action: every save restarts (#271, D-014). The settings are on
        # disk; the #202 handshake performs the start that picks them up (D-002 --
        # pickup is start-based, so a save that does not restart just defers itself
        # silently). Keyless included: the relaunched tool comes back as the #200 shop
        # window and opens this window again, which is that rule doing its job, not a
        # loop. If the tool has meanwhile died unclean (the only not-running case
        # left), _restart_and_relaunch's own liveness poll relaunches instead, and the
        # tool's startup stale-signal clear (#202) stops the leftover signal from
        # shutting the fresh instance down.
        self._restart_and_relaunch()   # owns the window from here (wait -> relaunch)

    def _reset_to_defaults(self):
        """#282, D-020: put the app-managed settings back to the shipped state and
        restart. One write of the managed settings, then _save's own restart lane.

        The values are FORCED, not derived from the form. The save signals
        (resolve_engine_save_signal / resolve_ptt_save_signal) express "did the control
        move?", and D-002 then leaves an untouched block exactly as found -- so a
        hand-typed invalid value (`"api": "grok"`, `"enabled": "yes"`) is displayed as
        the default it produces, would move no control, and would survive the very
        action meant to clear it. Forcing the managed keys is what makes a reset a
        reset, and it needs no new write function: the surgical merge already keeps
        every unmanaged block and every _comment.

        The keys are untouched STRUCTURALLY, not by promise: settings_io.write_env is
        the only .env writer and is never reached from here. The remembered engine in
        runtime_state.json stays too -- it records what the user did, it is not a
        setting (D-008: dropping a pin never touches the memory).

        No _loaded refresh and no re-render afterwards: every exit from
        _restart_and_relaunch destroys the window, so there is no next save to lie to.
        """
        ps_path = config.SCRIPT_DIR / "personal_settings.json"
        try:
            _data, corrupt = settings_io.read_personal_settings(ps_path)
        except Exception as e:
            # Unreadable bytes (locked / permission-denied): the write below aborts
            # on the same read (B1), so say so now instead of after a confirmation --
            # and say it as what it is, a read that failed, with a way out (#291).
            # This read IS this path's pre-flight (it has to happen anyway, to choose
            # the confirmation body); _save runs settings_io.unreadable_save_target
            # because it has no read of its own, and both land in the same strings.
            messagebox.showerror(
                strings.t("dlg.readfail.title", self.lang),
                strings.t("dlg.readfail.body", self.lang).format(file=ps_path.name)
                + "\n\n" + str(e))
            return
        # A file the read cannot carry -- corrupt JSON, non-object, undecodable
        # bytes: the reset takes D-026's backup lane like any deliberate write, so
        # the hand-written blocks live on in the timestamped backup and the second
        # confirmation body promises exactly that (it stopped claiming they are
        # lost). The #239 gate covers the SILENT language write; this one the user
        # confirms.
        body_key = "dlg.reset.body_corrupt" if corrupt is not None else "dlg.reset.body"
        # icon + default follow D-011's shape: the action cannot be undone, so the
        # preselected answer is the preserving one and there is no click-through path.
        if not messagebox.askyesno(strings.t("dlg.reset.title", self.lang),
                                   strings.t(body_key, self.lang),
                                   icon=messagebox.WARNING, default=messagebox.NO):
            return
        try:
            backup, losses = settings_io.save_personal_settings(
                ps_path,
                # The shipped scheme: its diff vs config.DEFAULT_HOTKEYS is empty, so
                # the block keeps only its _comment and any parked "_" key, or drops.
                hotkeys_effective=config.DEFAULT_HOTKEYS,
                # No startup pin is the shipped state (D-008: the remembered engine
                # then decides, untouched).
                default_api=settings_io.REMOVE_API_PIN,
                example_path=config.SCRIPT_DIR / "personal_settings.example.json",
                # The language a fresh install on this machine shows (D-033, D-020
                # addendum) -- the same call __init__ falls back to, never the
                # window's current self.lang. Written rather than removed: there is
                # no removal sentinel for the ui block, and behaviour is what matters.
                ui_language=strings.default_ui_language(),
                # Only `enabled` is touched, so a hand-tuned trigger, insert path and
                # the three timings survive (D-002 addendum, #233).
                ptt_enabled=False, switches=config.SWITCHES)
        except Exception as e:
            # _save's lane: the write is atomic, aborts on an unreadable target and
            # on a failed D-026 backup rename (no backup, no overwrite), so nothing
            # is left half-written and the window stays open to fix the file.
            self._log_write_abort("reset-abort", e)
            messagebox.showerror(
                strings.t("dlg.savefail.title", self.lang),
                strings.t("dlg.savefail.body", self.lang) + "\n\n" + str(e))
            return
        self._log_backup(backup, losses)
        self._restart_and_relaunch()   # owns the window from here (wait -> relaunch)

    def _launch_tool(self):
        try:
            subprocess.Popen(
                ["cmd.exe", "/c", str(config.SCRIPT_DIR / "Thoughtborne.bat")],
                cwd=str(config.SCRIPT_DIR), creationflags=CREATE_NEW_CONSOLE)
            return True
        except Exception:
            return False

    def _restart_and_relaunch(self):
        """#202: tell the running tool to exit (a signal file it polls ~1 Hz), wait
        for its D-004 single-instance mutex NAME to vanish, then relaunch via the
        normal _launch_tool lane. The save has already succeeded.

        root.after-based so the window stays responsive during the wait; the rail is
        frozen and the window's [X] neutralized so a mid-restart close can't strand a
        half-done state (tool told to exit, nobody relaunching). On timeout an honest
        dialog and NO launch -- the tool is never killed (spec). The signal is written
        here, in _save's tail AFTER the settings files, so the relaunched tool reads
        the new state.

        Two-phase deadline. RESTART_WAIT_SECONDS is the PRE-ACK budget: the tool must
        delete (consume) the signal within it, or it counts as non-responsive and the
        timeout fires promptly and honestly. The instant the signal file is gone (the
        tool's ACK -- taken before the mutex frees, since consume LEADS the shutdown),
        the deadline stretches once to the generous RESTART_SHUTDOWN_GRACE_SECONDS so a
        long-but-healthy salvage+teardown -- the advertised mid-recording restart -- is
        not cut off by a false "did not close" dialog.
        """
        sig_path = restart_signal.signal_path(config.SCRIPT_DIR)
        if not restart_signal.request_restart(sig_path):
            # Could not even write the signal -- settings are saved, tool runs on.
            messagebox.showerror(strings.t("dlg.restartfail.title", self.lang),
                                 strings.t("dlg.restartfail.body", self.lang))
            self.root.destroy()
            return
        self._set_rail_waiting()
        self.root.protocol("WM_DELETE_WINDOW", lambda: None)  # reverted by destroy()
        deadline = time.monotonic() + restart_signal.RESTART_WAIT_SECONDS
        consumed = False    # flips once, when the tool deletes the signal (its ACK)

        def _poll():
            nonlocal deadline, consumed
            if not restart_signal.tool_is_running():
                # The mutex name is gone (the kernel frees it on the old instance's
                # exit): relaunch the fresh, re-configured instance.
                if not self._launch_tool():
                    messagebox.showerror(strings.t("dlg.startfail.title", self.lang),
                                         strings.t("dlg.startfail.body", self.lang))
                self.root.destroy()
                return
            # Tool still up. The instant the signal file is gone it has consumed the
            # request and committed to the clean shutdown, whose mid-recording salvage
            # can outlast the pre-ACK budget -- stretch the deadline once to the
            # post-ACK grace. Watched before tool_is_running goes False: consume leads
            # the shutdown, the mutex frees only at process exit.
            if not consumed and not restart_signal.signal_present(sig_path):
                consumed = True
                deadline = time.monotonic() + restart_signal.RESTART_SHUTDOWN_GRACE_SECONDS
            if time.monotonic() >= deadline:
                if not consumed:
                    # Retract the un-consumed request so a tool that recovers later (a #128
                    # wedge clearing, an AV lock releasing) can't consume the relic and shut
                    # itself down minutes after this dialog with nobody to relaunch it.
                    restart_signal.consume_restart_signal(sig_path)
                messagebox.showerror(strings.t("dlg.restarttimeout.title", self.lang),
                                     strings.t("dlg.restarttimeout.body", self.lang))
                self.root.destroy()
                return
            self.root.after(restart_signal.POLL_INTERVAL_MS, _poll)

        _poll()

    def _set_rail_waiting(self):
        """Freeze the window's actions for the #202 restart wait: disable both rail
        buttons and label the acting one 'Restarting…'. Handles either rail -- the
        wizard's next/back or everyday's save/cancel. The header's language radios
        stay live: a switch during the wait writes ui.language again, which is
        self-inflicted and minor, and not worth a third frozen control."""
        self._restarting = True   # from here update_rail / _render_rail leave the rail alone
        if self.first_run:
            acting, other = self.next_btn, self.back_btn
        else:
            acting, other = self.save_btn, self.cancel_btn
        acting.config(text=strings.t("btn.restarting", self.lang), state="disabled")
        other.config(state="disabled")
        # The reset (#282) is an action of the window too, but it sits on a TAB, so
        # the rail freeze above does not reach it. Without this a second click during
        # the deliberately responsive restart wait -- after a save just as much as
        # after a reset -- would write a second signal, start a second poll loop and
        # destroy the window twice.
        if self.reset_btn is not None:
            self.reset_btn.config(state="disabled")


def _probe_viewable(root):
    """Best-effort `winfo_viewable()` as 0/1, or None on any fault (#203)."""
    try:
        return int(bool(root.winfo_viewable()))
    except Exception:
        return None


def _probe_rect(root):
    """Best-effort on-screen window rect as 'WxH+X+Y', or None on any fault (#203)."""
    try:
        return (f"{root.winfo_width()}x{root.winfo_height()}"
                f"+{root.winfo_rootx()}+{root.winfo_rooty()}")
    except Exception:
        return None


def _probe_foreground(root):
    """Best-effort 'is our window the OS foreground window' -> 'Y'/'N', or None (#203).

    Windows-only (ctypes), fully guarded, so it renders as '?' off-Windows or on any
    fault and the visible: line never depends on it. winfo_id() can be a child HWND, so
    walk to the root owner (GetAncestor GA_ROOT) before comparing; argtypes are pinned
    to c_void_p so a 64-bit HWND is not truncated to a C int. A private WinDLL instance
    (settings_instance's pattern) so pinning those argtypes never mutates the
    process-wide ctypes.windll.user32 other code shares."""
    try:
        if os.name != "nt":
            return None
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetAncestor.restype = ctypes.c_void_p
        user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.GetForegroundWindow.restype = ctypes.c_void_p
        GA_ROOT = 2
        hwnd = user32.GetAncestor(ctypes.c_void_p(root.winfo_id()), GA_ROOT)
        fg = user32.GetForegroundWindow()
        return "Y" if hwnd and fg and hwnd == fg else "N"
    except Exception:
        return None


def _bind_startup_timing(root, t_tk, t_size, t_construct, first_run):
    """Write startup-timing lines to thoughtborne.log at first window map (#195) and,
    since #203, at first paint, so the spawn-to-visible latency is diagnosable on a
    real machine. Quiet and file-only; everything guarded -- instrumentation must never
    delay or break the app. The app has no logger of its own, so a single plain append
    beside the tool's own 'Opened the settings app' line is the cheapest sink: no
    RotatingFileHandler (a two-process rotation would race), just one open-append at a
    rare user event. A line missed by the tool's own log rotation mid-append is
    harmless -- try/except swallows it and the check can simply be repeated.

    Two lines: `[SETTINGS] startup:` at Tk's internal first `<Map>` (unchanged), and
    `[SETTINGS] visible:` at the first paint activity in the window. Tk maps a window
    before the OS realizes and paints it, so `<Map>` alone is decoupled from being
    visible; the gap between the two `total` figures IS the map-to-visible latency #203
    chased. The signal is `<Expose>` on the root, which -- through the toplevel's
    bindtags -- fires for the first paint of *any* widget in the window, not strictly
    the toplevel's own paint, so it marks the earliest paint activity rather than a
    frame-accurate present. It is diagnostic, not a proof of visibility, but since it
    can only dispatch once the mainloop is free (i.e. after the storm drains) it
    honestly reflects the order of magnitude."""
    state = {"done": False, "expose_done": False, "t_map": None}

    def _on_first_map(_evt):
        if state["done"]:
            return
        state["done"] = True
        try:
            t_map = time.perf_counter()
            state["t_map"] = t_map
            parts = []
            if _SPAWN_TS is not None:
                parts.append(f"spawn->entry={_WALL_ENTRY - _SPAWN_TS:.2f}s")
            parts.append(f"import={_T_IMPORTS - _T_MODTOP:.2f}s")
            parts.append(f"tk.Tk={t_tk - _T_IMPORTS:.2f}s")
            parts.append(f"size={t_size - t_tk:.2f}s")
            parts.append(f"construct={t_construct - t_size:.2f}s")
            parts.append(f"first-map={t_map - t_construct:.2f}s")
            if _SPAWN_TS is not None:
                parts.append(f"total={time.time() - _SPAWN_TS:.2f}s")
            mode = "firstrun" if first_run else "settings"
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            settings_visibility.append_log_line(
                config.LOG_FILE, settings_visibility.format_settings_line(
                    stamp, "startup", f"{' '.join(parts)} mode={mode}"))
        except Exception:
            pass

    def _on_first_expose(_evt):
        if state["expose_done"]:
            return
        state["expose_done"] = True
        try:
            t_expose = time.perf_counter()
            t_map = state["t_map"]
            map_to_expose = (t_expose - t_map) if t_map is not None else None
            total = (time.time() - _SPAWN_TS) if _SPAWN_TS is not None else None
            mode = "firstrun" if first_run else "settings"
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            line = settings_visibility.format_visible_line(
                stamp, map_to_expose, total,
                _probe_viewable(root), _probe_foreground(root), _probe_rect(root),
                mode)
            settings_visibility.append_log_line(config.LOG_FILE, line)
        except Exception:
            pass

    try:
        root.bind("<Map>", _on_first_map, add="+")
        root.bind("<Expose>", _on_first_expose, add="+")
    except Exception:
        pass


def main():
    try:
        parser = argparse.ArgumentParser(add_help=False)
        parser.add_argument("--first-run", action="store_true",
                            help="force first-run wizard mode; the app also "
                                 "auto-promotes to it when no API key is stored yet "
                                 "(#163)")
        args, _ = parser.parse_known_args()

        # Single-instance guard (#196, D-009): keep the settings app to one window. A
        # second launch -- another Ctrl+Alt+G / --first-run spawn from the running tool
        # (the only spawn path since #223/D-014) -- brings the existing window to the
        # front and exits silently, rather than stacking a second independent editor of
        # .env / personal_settings.json (D-002). Focus IS the feedback for a GUI, so no
        # notice (unlike the tool's D-004 refuse). Checked before tk.Tk() so no window
        # is built only to be discarded. settings_instance is fail-open: any guard
        # fault just starts normally, never costing a launch.
        _handle, already = settings_instance.create_instance_mutex()
        if already:
            # Log the focus outcome (#203, D-009): the raise is best-effort and was
            # previously silent, so the log could not tell a successful raise from a
            # no-op. Same sink as the startup line -- guarded in append_log_line since
            # #240 -- written before tk.Tk() in this second process.
            outcome = settings_instance.focus_existing_settings_window()
            settings_visibility.append_log_line(
                config.LOG_FILE, settings_visibility.format_settings_line(
                    time.strftime("%Y-%m-%d %H:%M:%S"), "focus-existing", outcome))
            sys.exit(0)

        # Import-time configuration warnings, into the log this window's user can be
        # pointed at (#240). config collects them instead of logging them (#206/#238),
        # and its replay goes through a logger -- which in this process has no handler
        # and would end on stderr, i.e. DEVNULL. So replay them here, through the same
        # sink: the settings window IS the repair surface for a broken .env or
        # personal_settings.json, and its own log trail should name what needs
        # repairing. Written after the single-instance guard (a focus-and-exit second
        # process should not repeat them) and before tk.Tk(), so they stand above any
        # error: block a construction fault writes next.
        for _msg in config.IMPORT_WARNINGS:
            settings_visibility.append_log_line(
                config.LOG_FILE, settings_visibility.format_settings_line(
                    time.strftime("%Y-%m-%d %H:%M:%S"), "import-warning", _msg))

        _enable_high_dpi()
        root = tk.Tk()
        t_tk = time.perf_counter()
        try:
            root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
        except Exception:
            pass
        # The ttk theme is no longer pinned here: SettingsApp.__init__ applies clam +
        # our explicit styling as its first step (#155, D-010), so every entry point --
        # the app, the render harness, a test -- gets the same window.
        # Size before constructing the app so the geometry is in place even if __init__
        # pops a modal load-failure dialog; the sizing is pure DPI + screen, no widgets
        # needed.
        _size_window(root)
        t_size = time.perf_counter()

        # #163: open the wizard on the explicit flag (thoughtborne.py's keyless hook) OR
        # when no readable key is stored yet -- so the installer hand-off, which passes
        # no flag, lands on the guided wizard on a fresh keyless machine, while a re-run
        # over a keyed install still opens the plain settings dialog. read_env never
        # raises.
        env = settings_io.read_env(config.SCRIPT_DIR / ".env")
        first_run = settings_io.resolve_first_run(args.first_run, env)
        SettingsApp(root, first_run=first_run)
        t_construct = time.perf_counter()

        _bind_startup_timing(root, t_tk, t_size, t_construct, first_run)
        root.mainloop()
    except Exception:
        # Everything outside a widget callback: constructing the window, and whatever
        # mainloop() itself raises (#240). Without this, a failure here is a silent
        # no-op -- all three streams are DEVNULL (#222/#227) and the tool never reads
        # the exit code, so the log would say "Opened the settings app" and nothing
        # more, while Ctrl+Alt+G visibly did nothing. Log the reason, then re-raise:
        # production loses nothing by it, and a console start keeps its stderr
        # traceback and its non-zero exit. SystemExit (the focus-existing sys.exit(0))
        # and KeyboardInterrupt are BaseExceptions and pass through untouched. A
        # failure at import time is above this frame and out of reach by nature -- the
        # tool's own log line is the only trace of that one.
        settings_visibility.append_log_line(
            config.LOG_FILE, settings_visibility.format_error_block(
                time.strftime("%Y-%m-%d %H:%M:%S"), "main", *sys.exc_info()))
        raise


if __name__ == "__main__":
    main()
