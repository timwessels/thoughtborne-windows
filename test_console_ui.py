#!/usr/bin/env python3
"""Width and charset verification for the Cockpit console renderer (#109).

Runs on plain Python -- no Windows, no audio, no hotkeys -- so `console_ui`'s
every emitted panel/strip is checked programmatically (the #109 acceptance
point). `config` is import-safe off Windows, so fixtures use the real labels,
hotkeys and carousel order.

    python3 test_console_ui.py          # verify, exit non-zero on any violation
    python3 test_console_ui.py --show   # also print every screen for eyeballing

What each rendered block is checked for:
  1. framed: every SGR-stripped line is exactly 70 cells; corners are correct.
  2. plain twin: ansi=False render is line-for-line the same length as the
     SGR-stripped ansi=True render (frames stay aligned), carries no ESC, and
     is ASCII.
  3. ansi=True: every non-ASCII glyph is in the CP437 safe set.
  4. red (SGR 31) appears only in error renderings.
  5. KEYS grid anchored at columns 2/24/46 and reading W A D / Y H X / P R L /
     6 G T / 4 -- full rows, a shorter last one on the same anchors, quit closing
     it -- beneath the headers of #276 (the shared Ctrl+Alt lead, and the MODEL
     header in the SWITCHED panel's one form); OK/WAITING seq block at column 41.
     Every key fixture is built from config.DEFAULT_HOTKEYS with the app's own
     helpers (D-019), so no copy of the canonical action order lives here.
  6. logo fold-in (#109): the active a5 masthead mark renders in ANSI and drops
     in the plain twin; every routine strip carries the monochrome bullet header
     (with its plain 'o' twin) plus one headroom line.
  7. the pair contract (D-019): the renderer's key tables cover the shipped
     actions, the cell budgets stay derived, and every key-bearing surface --
     grid, strips, footers and panels -- holds its geometry and shows the right
     key under rebound hotkey schemes, prose naming the full combo.
  8. the app half of that contract, read as source: `thoughtborne.py` derives no
     key of its own and hands its pairs out in the canonical order unreordered,
     and a stress sweep over every legal combo length proves no framed line can
     leave 70 cells.
  9. the app <-> fixture seam in both directions (#299): every parameter the app
     hands a renderer is one the fixtures render, every parameter the fixtures
     set is one the app passes (#295), and both sides name the same strip actions.
 10. pass-through (#299): a parameter the stress tables classify as visible must
     show its value in the rendering -- a surface can go silent (#281) with every
     framed line still exactly 70 cells wide. A flag has the other failure: it
     puts no value anywhere, so what is asserted is that its two states render
     different screens (#311) -- a lost flag makes a surface wrong, not silent.
 11. the masthead's version token (#297): the tagline flush with the start of the
     wordmark, the token dim and flush with its right edge, dropped whole --
     never shortened -- when it is over budget or carries a character outside
     [A-Za-z0-9.+_-].
 12. the paused recording strip (#350): the running one with exactly its header
     line changed, bold yellow, under every scheme -- so it still names the key
     that resumes.
 13. the engine list (#355): each engine's own hotkey in front of its name or, without
     a shared lead or the room for one, in full behind it.
"""
import ast
import functools
import inspect
import itertools
import re
import sys
from pathlib import Path

import console_ui as u
import hotkey_parse as hp   # the canonical modifier order + key set the ladder derives from
import release_check        # the real address the update notice has to carry
import settings_io          # PRESET_FKEYS as an override fixture; stdlib-only
from config import (API_DISPLAY, API_KEY_ENV, AVAILABLE_APIS, DEFAULT_API,
                    DEFAULT_HOTKEYS, ENGINE_ACTIONS, LOG_FILE, engine_has_key)
from hotkey_parse import canonical_combo, common_prefix, format_combo

SHOW = "--show" in sys.argv

_SGR = re.compile(r"\x1b\[[0-9;]*m")
def strip(s):
    return _SGR.sub("", s)

# CP437 safe set (terminal-constraints.md) + U+2022 bullet (conhost best-fits it
# to 0x07; see charset-korrektur-bullet.md) + U+25A1, the lost-key placeholder:
# outside CP437, accepted for modern Windows consoles by maintainer decision
# (#340). Written out here rather than read off u.LOST_KEY_GLYPH on purpose --
# the safe set is this driver's own contract with the renderer, so swapping the
# glyph is a decision that costs two lines, not one that slips through.
SAFE = set("─│┌┐└┘├┤┬┴┼═║╔╗╚╝╠╣╦╩╬█▓▒░▀▄▌▐■•□")

RED_OK = {  # renderings allowed to carry red (error states)
    "transcription_failed", "insert_failed", "selftest_failed",
    "device_loss", "mic_failed", "hotkeys_failed", "switch_failed",
}

failures = []
shown = []


def _record(msg):
    failures.append(msg)


def check_block(name, lines, *, ansi, red_key=None):
    """Generic per-block assertions (widths, corners, charset, red exclusivity).
    `red_key` names the rendering for the red rule when `name` also carries the
    scheme it was rendered under (check_footer_schemes)."""
    red_key = name if red_key is None else red_key
    joined = "".join(lines)
    for i, ln in enumerate(lines):
        v = strip(ln)
        if len(v) > u.MAXCOL:
            _record(f"{name}[{i}] len {len(v)} > {u.MAXCOL}: {v!r}")
        if v != "" and len(v) != u.W:
            _record(f"{name}[{i}] framed len {len(v)} != {u.W}: {v!r}")
            continue
        if v:
            corners_l = "╔╠╚║┌└│" if ansi else "+|"
            corners_r = "╗╣╝║┐┘│" if ansi else "+|"
            if v[0] not in corners_l or v[-1] not in corners_r:
                _record(f"{name}[{i}] bad frame edges: {v!r}")
        # charset
        if ansi:
            for ch in v:
                if ord(ch) >= 128 and ch not in SAFE:
                    _record(f"{name}[{i}] non-CP437 glyph {ch!r}: {v!r}")
        else:
            if "\x1b" in ln:
                _record(f"{name}[{i}] plain line carries ESC: {ln!r}")
            for ch in ln:
                if ord(ch) >= 128:
                    _record(f"{name}[{i}] plain non-ASCII {ch!r}: {ln!r}")
    # red exclusivity (only checkable on the styled ansi render)
    if ansi:
        codes = re.findall(r"\x1b\[([0-9;]+)m", joined)
        has_red = any("31" in c.split(";") for c in codes)
        if has_red and red_key not in RED_OK:
            _record(f"{name} uses red (SGR 31) but is not an error rendering")
        if not has_red and red_key in RED_OK:
            _record(f"{name} is an error rendering but carries no red tag")


def twin(name, fn, **kw):
    """The ansi=False render must be line-for-line length-equal to the SGR-
    stripped ansi=True render. Skipped for the wordmark masthead (the 3-row
    wordmark deliberately collapses to one plain line, changing the count)."""
    a = fn(ansi=True, **kw)
    p = fn(ansi=False, **kw)
    if len(a) != len(p):
        _record(f"{name}: plain line count {len(p)} != ansi {len(a)}")
        return
    for i, (la, lp) in enumerate(zip(a, p)):
        if len(strip(la)) != len(lp):
            _record(f"{name}[{i}] twin length {len(lp)} != {len(strip(la))}: "
                    f"A={strip(la)!r} P={lp!r}")


# ---- fixtures from the real config -------------------------------------------
def lineup_for(current, scheme=DEFAULT_HOTKEYS):
    """All engines keyed -- the normal, fully-configured masthead: the `current`
    row is bold, the rest plain, none greyed. The app's _lineup_data(), rebuilt; the
    fifth field is the engine's own hotkey out of `scheme` (#355)."""
    return lineup_keyed(current, set(API_KEY_ENV.values()), scheme)


def lineup_keyed(current, present, scheme=DEFAULT_HOTKEYS):
    """A lineup with only `present` (a set of env-var names) configured, so a row
    whose key is absent carries has_key=False and renders dim (#200). Pass
    current=None for the fully-keyless shop-window (no bold row, every row grey)."""
    return [(API_DISPLAY[a]["label"], API_DISPLAY[a]["descriptor"],
             a == current, API_KEY_ENV[a] in present, combo_for(scheme, name))
            for name, a in ENGINE_ACTIONS.items()]


def pairs_for(scheme, names=None):
    """The app's _pairs(), rebuilt from the same functions -- the order comes
    from the scheme dict's own iteration, so no copy of it lives here (D-019).
    Without `names`, what the KEYS grid gets: every action but the engine hotkeys,
    which the engine list shows (D-038).
    Built on the pristine DEFAULT_HOTKEYS rather than the effective HOTKEYS: the
    anchor assertions below assume the shipped scheme, and a checkout with its
    own personal_settings.json override must not break the ladder."""
    return [(n, combo_for(scheme, n))
            for n in scheme if (n not in ENGINE_ACTIONS if names is None else n in names)]


def combo_for(scheme, name):
    """One display combo out of a scheme -- pairs_for for a single action, so a
    fixture's switch_key/start_key come from the very scheme it renders."""
    return format_combo(scheme[name])


def pairs_lost(pairs, lost):
    """A pair list with the combos of the `lost` actions replaced by the
    placeholder -- exactly what the app's _show hands a surface for an action
    another application holds (#340). Takes the finished pairs rather than a
    scheme, so a footer keeps its own #115 order and no fixture grows an order
    of its own."""
    return [(n, u.LOST_KEY_GLYPH if n in lost else c) for n, c in pairs]


PAIRS = pairs_for(DEFAULT_HOTKEYS)
_prefix = common_prefix(DEFAULT_HOTKEYS[n] for n, _ in PAIRS)
KEY_PREFIX = format_combo(_prefix) if _prefix else None
# Which actions a box shows -- sets, deliberately: pairs_for supplies the order.
REC_ACTIONS = {"stop_recording_clipboard", "stop_recording_send",
               "stop_recording_no_insert", "stop_recording_keyboard",
               "cancel_recording", "pause_recording"}
WAIT_ACTIONS = {"stop_recording_clipboard", "stop_recording_keyboard"}
REC_STOPS = pairs_for(DEFAULT_HOTKEYS, REC_ACTIONS)
WAIT_STOPS = pairs_for(DEFAULT_HOTKEYS, WAIT_ACTIONS)
# #340: the real field case -- KeePass's default auto-type hotkey is Ctrl+Alt+A,
# the shipped clipboard stop -- and a two-key loss beside it. The grids take the
# names (they show the placeholder), the panel the pairs (it names the combos).
LOST_ONE = {"stop_recording_clipboard"}
LOST_TWO = {"stop_recording_clipboard", "stop_recording_send"}
STOLEN_ONE = pairs_for(DEFAULT_HOTKEYS, LOST_ONE)
STOLEN_TWO = pairs_for(DEFAULT_HOTKEYS, LOST_TWO)
UPDATE = dict(latest="1.10.0", installed="1.9.0", url=release_check.LATEST_URL)     # #136

# the one MODEL header form (#276): masthead, switched and switch_failed alike.
# Through combo_for, like every other fixture combo, so the display spelling comes
# from the scheme rather than from a hand-written copy of it.
SWITCH = combo_for(DEFAULT_HOTKEYS, "switch_api")
PASTE = combo_for(DEFAULT_HOTKEYS, "stop_recording_clipboard")
OPEN = combo_for(DEFAULT_HOTKEYS, "open_history")
START = combo_for(DEFAULT_HOTKEYS, "start_recording")
RETRY = combo_for(DEFAULT_HOTKEYS, "retry_last_failed")
SETTINGS = combo_for(DEFAULT_HOTKEYS, "open_settings")


def footer_for(scheme, retry=False):
    """The app's _footer_keys(), rebuilt: [(action_name, display_combo)] in the
    #115 footer order the renderer itself owns since #290 -- record .
    history/retry . model . quit."""
    names = u.FOOTER_ACTIONS_RETRY if retry else u.FOOTER_ACTIONS
    return [(n, combo_for(scheme, n)) for n in names]


FOOTER = footer_for(DEFAULT_HOTKEYS)
FFOOTER = footer_for(DEFAULT_HOTKEYS, retry=True)
# The two panels whose retry prose comes out of the footer (#290): the plain
# footer carries open_history in that slot, so they must be rendered with the
# retry one -- the ladder renders what the app renders, and G3b below pins that
# the app really hands it to them. Exactly two: every other surface takes the
# plain footer, mic_failed included -- nothing was recorded there, so its `R`
# would reach for an unrelated earlier take (#295).
_RETRY_FOOTER = {"render_transcription_failed", "render_device_loss"}

PATHS = [  # four checkout depths, shallow to deep (console width stress)
    r"C:\thoughtborne",
    r"D:\Drive\_Code\thoughtborne",
    r"C:\Users\Sample User\Documents\thoughtborne",
    r"C:\Users\SecondUser\Downloads\thoughtborne-windows-main",
]
# #200 keyless shop-window guidance line under the lineup (the app composes it
# from the live open-settings combo; here the shipped Ctrl+Alt+G).
GUIDANCE = "To enable dictation, enter an API key in Settings (Ctrl+Alt+G)"

# #297 masthead version token: the three forms that ship (an installed release, a
# dev build stamped into the ZIP at build time, a checkout), the longest one the
# geometry still holds, one column past it, and one that would fit but carries a
# character outside the class -- the plain twin is ASCII, so a `ü` in
# pyproject.toml has to leave no trace. The budget is derived from the wordmark
# and the tagline, never typed out.
VER_BUDGET = len(u.WM[0]) - len(u.TAGLINE) - 1
VER_RELEASE = "v1.1.0"
VER_CHECKOUT = "v1.1.0+aa8f43a"
VER_DEV = "v1.1.0+dev.50854a6"      # #306: a test build, stamped into the ZIP
# The widest that form can grow to -- spelled out rather than derived, which is the
# whole point: VER_MAX shrinks along with the budget, so only a literal worst case
# catches a wordmark or tagline change that starts dropping the longest version the
# tool actually ships (which the renderer drops WHOLE, so nothing else says so).
VER_DEV_MAX = "v10.20.30+dev.50854a6"
VER_MAX = "v" + "9" * (VER_BUDGET - 1)
VER_OVER = VER_MAX + "9"
VER_JUNK = "v1.1.0ü"


def run(name, fn, kwargs):
    for ansi in (True, False):
        lines = fn(ansi=ansi, **kwargs)
        check_block(name, lines, ansi=ansi)
        if SHOW and ansi:
            shown.append((name, lines))


# ---- #109 logo fold-in: active a5 mark, bullet strip header, +1 headroom -----
def check_logo_state():
    """Exercise the branding once it is switched on: the a5 mark in the masthead,
    the `• THOUGHTBORNE` / `o THOUGHTBORNE` header and its headroom on every
    routine strip."""
    if u.ACTIVE_LOGO_MARK is not u.LOGO_MARK_A5:
        _record("ACTIVE_LOGO_MARK is not the a5 mark")
    if u.ACTIVE_STRIP_HEADER != "THOUGHTBORNE":
        _record("ACTIVE_STRIP_HEADER is not 'THOUGHTBORNE'")

    strips = [
        ("rec", u.render_rec_strip, dict(stops=REC_STOPS)),
        ("rec/paused", u.render_rec_strip, dict(stops=REC_STOPS, paused=True)),
        ("ok", u.render_ok_strip, dict(seq=12, chars=184, sent=False,
                                       model_label="Soniox Live", footer=FOOTER)),
        ("waiting", u.render_waiting_strip, dict(seq=12, chars=184, stops=WAIT_STOPS)),
        ("cancelled", u.render_cancelled_strip, {}),
        ("saved", u.render_saved_strip, dict(duration=12.3, retry_key=RETRY)),
    ]
    for name, fn, kw in strips:
        a = fn(ansi=True, **kw)
        p = fn(ansi=False, **kw)
        if not strip(a[0]).startswith("┌── • THOUGHTBORNE "):
            _record(f"{name}: ANSI strip header missing the bullet: {strip(a[0])!r}")
        if not p[0].startswith("+-- o THOUGHTBORNE "):
            _record(f"{name}: plain strip header missing the 'o' twin: {p[0]!r}")
        if "\x1b" in a[0]:
            _record(f"{name}: strip header border is not monochrome (carries SGR)")
        if strip(a[1])[1:-1].strip() or p[1][1:-1].strip():
            _record(f"{name}: headroom line not blank: {strip(a[1])!r} / {p[1]!r}")

    # a5 disc: rendered beside the wordmark in ANSI, gone from the plain twin
    # (which collapses to WM_PLAIN).
    mkw = dict(lineup=lineup_for(DEFAULT_API), keys=PAIRS,
               history_path=PATHS[1] + r"\history", switch_key=SWITCH,
               start_key=START, logo_lines=u.ACTIVE_LOGO_MARK, with_wordmark=True)
    ma = u.render_masthead(ansi=True, **mkw)
    mp = u.render_masthead(ansi=False, **mkw)
    mid = u.LOGO_MARK_A5[1]                       # "▄▀▀████" -- the unambiguous mark row
    if not any(mid in strip(ln) for ln in ma):
        _record("masthead: a5 mark not present in the ANSI render")
    if any(mid in ln for ln in mp):
        _record("masthead: a5 mark leaked into the plain twin")
    if not any(u.WM_PLAIN in ln for ln in mp):
        _record("masthead: plain twin lost the WM_PLAIN wordmark")


# ---- #115 brand accent: masthead wordmark + mark only ------------------------
ACC = f"\x1b[{u.ACCENT}m"    # the accent SGR as it appears inline


def _masthead(ansi, *, logo=True, wordmark=True, scheme=DEFAULT_HOTKEYS,
              version=VER_CHECKOUT):
    """A masthead off one hotkey scheme -- grid, switch and start combo all
    derived from it, so a fixture can never render two schemes at once. The
    version defaults to the form the maintainer's own copy shows (#297), so every
    check built on this helper sees the token."""
    return u.render_masthead(
        lineup_for(DEFAULT_API), pairs_for(scheme), PATHS[1] + r"\history",
        combo_for(scheme, "switch_api"), combo_for(scheme, "start_recording"),
        logo_lines=(u.ACTIVE_LOGO_MARK if logo else None), with_wordmark=wordmark,
        version=version, ansi=ansi)


def check_accent_state():
    """The brand accent (#115) rides only on the masthead wordmark + logo mark;
    never the tagline, never a strip/panel, and it never trips red-exclusivity."""
    if "31" in u.ACCENT.split(";"):
        _record("ACCENT constant contains the red code (31) -- red must stay error-exclusive")

    ma = _masthead(True)
    wm_rows = [i for i, ln in enumerate(ma)
               if any(w in strip(ln) for w in u.WM)]        # the 3 mark+wordmark rows
    for i, ln in enumerate(ma):
        if i in wm_rows and ACC not in ln:
            _record(f"masthead accent: wordmark row {i} not accented")
        if i not in wm_rows and ACC in ln:
            _record(f"masthead accent: leaked onto non-wordmark line {i}: {strip(ln)!r}")
    if any(u.TAGLINE in strip(ln) and ACC in ln for ln in ma):
        _record("masthead accent: the tagline must not be accented")
    # #297: the version shares that row and takes the same rule -- dim, never the
    # brand accent (the leak sweep above covers the accent half; this pins the
    # styling it does carry, and that there is a token at all).
    vrow = next((ln for ln in ma if VER_CHECKOUT in strip(ln)), None)
    if vrow is None:
        _record("masthead accent: no version token on the rendered masthead")
    elif f"\x1b[{u.DIM}m{VER_CHECKOUT}" not in vrow:
        _record(f"masthead accent: the version token is not dim: {strip(vrow)!r}")
    if any("\x1b" in ln for ln in _masthead(False)):
        _record("masthead accent: plain masthead carries an escape sequence")

    # accent is exclusive to the masthead wordmark/mark -- no strip/panel takes it
    model, lu = "Soniox Live", lineup_for(DEFAULT_API)
    others = [
        u.render_rec_strip(REC_STOPS, ansi=True),
        u.render_rec_strip(REC_STOPS, paused=True, ansi=True),
        u.render_ok_strip(12, 184, False, model, FOOTER, ansi=True),
        u.render_waiting_strip(12, 184, WAIT_STOPS, ansi=True),
        u.render_transcription_failed(12, model, FFOOTER, SETTINGS, ansi=True),
        u.render_transcription_failed(12, model, FFOOTER, SETTINGS,   # #159 reason block
                                      reason="no-connection", provider="Soniox",
                                      ansi=True),
        u.render_transcription_failed(12, model, FFOOTER, SETTINGS,   # #179 credits block
                                      reason="no-credit", provider="Soniox",
                                      ansi=True),
        u.render_mic_failed(model, FOOTER, ansi=True),   # #179
        u.render_device_loss(12.0, model, FFOOTER, ansi=True),
        u.render_switched_panel(model, lu, SWITCH, ansi=True),
    ]
    for lines in others:
        if ACC in "".join(lines):
            _record(f"accent leaked into a non-masthead render: {strip(lines[1])!r}")


def check_masthead_layout():
    """#115 masthead: three framed spacers (before MODEL/KEYS/History), tagline
    flush with the wordmark and the version flush with its right edge (#297),
    capitalised `History:` edge without the open hint -- plus the #276 header
    grammar (the KEYS lead, the one MODEL form)."""
    ma = [strip(ln) for ln in _masthead(True)]
    blank = "║" + " " * u.INNER + "║"
    blanks = [i for i, s in enumerate(ma) if s == blank]
    if len(blanks) != 3:
        _record(f"masthead layout: expected 3 framed spacers, found {len(blanks)}")

    def spacer_before(prefix, label):
        idx = next((i for i, s in enumerate(ma) if s.startswith(prefix)), None)
        if idx is None:
            _record(f"masthead layout: {label} line not found")
        elif ma[idx - 1] != blank:
            _record(f"masthead layout: no blank spacer before {label}: {ma[idx - 1]!r}")
    spacer_before("╠══ MODEL", "MODEL")
    spacer_before("╠══ KEYS", "KEYS")
    spacer_before("╚═ History:", "History edge")

    # tagline indent derived from the wordmark offset, not hardcoded
    markw = max(len(r) for r in u.LOGO_MARK_A5)
    gap = 4
    indent = max(0, (u.INNER - (markw + gap + len(u.WM[0]))) // 2)
    wm_offset = indent + markw + gap
    tag = next((s for s in ma if u.TAGLINE in s), "")
    inner = tag[1:-1]
    got = len(inner) - len(inner.lstrip(" "))
    if got != wm_offset:
        _record(f"masthead layout: tagline indent {got} != wordmark offset {wm_offset}")

    # #297: the version brackets the wordmark block from the other side -- its
    # right edge on the wordmark's last column, at least one space clear of the
    # tagline, derived from the same geometry rather than from the literal column.
    # The longest token the budget holds must still make that edge; the shipped
    # forms sit well inside it.
    # #306: the longest form the tool can ship has to make that edge too. Asserted
    # against the budget by name, so a shrunk budget fails here saying WHY rather
    # than only showing a missing token below.
    if len(VER_DEV_MAX) > VER_BUDGET:
        _record(f"masthead layout: the version budget ({VER_BUDGET}) no longer holds "
                f"the longest shipped form {VER_DEV_MAX!r} ({len(VER_DEV_MAX)} cols)")
    edge = wm_offset + len(u.WM[0]) - 1
    for token in (VER_RELEASE, VER_CHECKOUT, VER_DEV, VER_DEV_MAX, VER_MAX):
        row = next((strip(ln)[1:-1] for ln in _masthead(True, version=token)
                    if u.TAGLINE in strip(ln)), "")
        if token not in row:
            _record(f"masthead layout: version {token!r} missing from the tagline "
                    f"row: {row!r}")
            continue
        right = len(row.rstrip(" ")) - 1
        if right != edge:
            _record(f"masthead layout: version right edge {right} != wordmark "
                    f"edge {edge} ({token!r})")
        space = right - len(token) + 1 - (wm_offset + len(u.TAGLINE))
        if space < 1:
            _record(f"masthead layout: version crowds the tagline (gap {space})")

    # Dropped whole, never shortened -- the row then ends where the tagline ends,
    # with nothing behind it. Two ways in, and the second is why this is checked
    # here and not only through the charset lanes: a token one column over budget,
    # and a token that would fit but carries a character outside the class.
    for label, token in (("over-budget", VER_OVER), ("out-of-charset", VER_JUNK)):
        row = next((strip(ln)[1:-1] for ln in _masthead(True, version=token)
                    if u.TAGLINE in strip(ln)), "")
        if len(row.rstrip(" ")) - 1 != wm_offset + len(u.TAGLINE) - 1:
            _record(f"masthead layout: an {label} version was not dropped "
                    f"whole: {row!r}")

    # The markless branch (fixture-only -- the app always hands the a5 mark)
    # shares that row, so pin its two edges against its own rendered wordmark
    # rather than against a second copy of the renderer's arithmetic.
    nomark = [strip(ln)[1:-1] for ln in _masthead(True, logo=False)]
    wrow = next((s for s in nomark if u.WM[0] in s), "")
    ntag = next((s for s in nomark if u.TAGLINE in s), "")
    edges = (len(ntag) - len(ntag.lstrip(" ")), len(ntag.rstrip(" ")) - 1)
    want = (len(wrow) - len(wrow.lstrip(" ")), len(wrow.rstrip(" ")) - 1)
    if edges != want:
        _record(f"masthead layout (no mark): tagline/version edges {edges} != the "
                f"wordmark's {want}: {ntag!r}")

    # The plain twin has no right edge to align on, so it carries the token on its
    # one centered line -- the check is that it carries it at all, at the longest
    # length too. That the two forms share one budget is arithmetic nobody wrote
    # down (WM_PLAIN, INNER or WM would each shift it); a plain budget one column
    # too small drops the token here alone, where no width breaks and nothing says so.
    for token in (VER_CHECKOUT, VER_DEV_MAX, VER_MAX):
        ptag = next((s for s in _masthead(False, version=token)
                     if u.TAGLINE in s), "")
        if token not in ptag:
            _record(f"masthead layout: plain twin lost the version token "
                    f"{token!r}: {ptag!r}")

    # #276: the KEYS header carries the shared lead the grid's bare keys hang
    # from -- and only then; a mixed scheme (one bare F-key) leaves it plain.
    kline = next((s for s in ma if s.startswith("╠══ KEYS")), "")
    if not kline.startswith("╠══ KEYS  Ctrl+Alt + ═"):
        _record(f"masthead layout: KEYS header lacks the Ctrl+Alt lead: {kline!r}")
    mixed = [strip(ln) for ln in _masthead(
        True, scheme=dict(DEFAULT_HOTKEYS, start_recording="f9"))]
    kmixed = next((s for s in mixed if s.startswith("╠══ KEYS")), "")
    if not kmixed.startswith("╠══ KEYS ═"):
        _record(f"masthead layout: mixed-scheme KEYS header is not plain: {kmixed!r}")

    # #276: one MODEL header form -- the masthead's is the SWITCHED panel's line
    mzone = next((s for s in ma if s.startswith("╠══ MODEL")), "")
    switched = [strip(ln) for ln in u.render_switched_panel(
        API_DISPLAY[DEFAULT_API]["label"], lineup_for(DEFAULT_API), SWITCH, ansi=True)]
    szone = next((s for s in switched if s.startswith("╠══ MODEL")), "")
    if mzone != szone:
        _record(f"masthead layout: MODEL header {mzone!r} != SWITCHED panel's {szone!r}")
    # History edge: capitalised, label first (#115). Anything re-added beside the
    # path is caught elsewhere -- by the width (`dedge` does not shorten what it is
    # handed), by the path token in _STRESS_VISIBLE, and, if it names a key, by the
    # Ctrl+Alt counts.
    edge = ma[-1]
    if not edge.startswith("╚═ History: "):
        _record(f"masthead layout: History edge wrong: {edge!r}")


def check_ctrl_alt_counts():
    """The #115 rule as #276 and #277 re-scoped it: one lead per key list, next to
    the keys it anchors, plus the full combo wherever prose names a key (D-019) --
    so a panel that both explains and offers keys names the modifier more than
    once, and each fixture is pinned at exactly what it should read. The masthead
    is the orientation surface and spells it out: READY line, MODEL header (the lead
    of the engine hotkeys and the full stepping key, #355), KEYS lead, plus the keyless
    guidance line."""
    model, lu = "Soniox Live", lineup_for(DEFAULT_API)
    cases = [
        ("masthead", _masthead(True), 4),
        ("ready", _masthead(True, logo=False, wordmark=False), 4),
        ("masthead/keyless", _masthead_with(lineup_keyed(None, set()),
                                            guidance=GUIDANCE), 5),
        # #340: the verdict replaces the READY line, which was the masthead's
        # fourth-from-top naming of the lead -- MODEL header and KEYS lead remain,
        # and the placeholder in the grid names nothing.
        ("masthead/shortfall", _masthead_with(
            lineup_for(DEFAULT_API), keys=pairs_lost(PAIRS, LOST_ONE),
            keys_inactive=True), 3),
        ("masthead/keyless+shortfall", _masthead_with(
            lineup_keyed(None, set()), keys=pairs_lost(PAIRS, LOST_ONE),
            guidance=GUIDANCE, keys_inactive=True), 4),
        ("rec", u.render_rec_strip(REC_STOPS, ansi=True), 1),
        ("rec/paused", u.render_rec_strip(REC_STOPS, paused=True, ansi=True), 1),
        ("ok", u.render_ok_strip(12, 184, False, model, FOOTER,
                                 ansi=True), 1),
        ("ok/typing", u.render_ok_strip(12, 184, False, model, FOOTER,
                                        mode="typing", cap=4000, ansi=True), 1),
        ("typed_capped", u.render_typed_capped(4000, 30818, PASTE, model, FOOTER,
                                               ansi=True), 2),
        ("waiting", u.render_waiting_strip(12, 184, WAIT_STOPS, ansi=True), 1),
        ("cancelled", u.render_cancelled_strip(ansi=True), 0),
        ("saved", u.render_saved_strip(12.3, RETRY, ansi=True), 1),
        # retry prose + switch prose + the footer's lead
        ("transcription_failed", u.render_transcription_failed(
            12, model, FFOOTER, SETTINGS, ansi=True), 3),
        ("transcription_failed/reason", u.render_transcription_failed(   # #159 reason block adds none
            12, model, FFOOTER, SETTINGS, reason="no-connection",
            provider="Groq", ansi=True), 3),
        ("transcription_failed/auth", u.render_transcription_failed(     # #127 settings prose + lead
            12, model, FFOOTER, SETTINGS, reason="auth",
            provider="Soniox", ansi=True), 2),
        ("transcription_failed/credits", u.render_transcription_failed(  # #179 top-up prose + lead
            12, model, FFOOTER, SETTINGS, reason="no-credit",
            provider="Soniox", ansi=True), 2),
        ("insert_failed", u.render_insert_failed(
            12, WAIT_STOPS, model, FOOTER, ansi=True), 2),
        ("device_loss", u.render_device_loss(   # WHAT-NOW prose + the footer's lead
            12.0, model, FFOOTER, ansi=True), 2),
        ("mic_failed", u.render_mic_failed(   # #179: footer carries the sole Ctrl+Alt
            model, FOOTER, ansi=True), 1),
        ("selftest_failed", u.render_selftest_failed(
            "self-test failed -- no transcription received",
            (f"check your API key in Settings ({SETTINGS}),", f"then see {LOG_FILE.name} for details"),
            ansi=True), 1),
        ("hotkeys_failed", u.render_hotkeys_failed(ansi=True), 0),
        ("switch_failed", u.render_switch_failed(
            model, lu, SWITCH, SETTINGS, missing=["SONIOX_API_KEY"], ansi=True), 3),
        ("switched", u.render_switched_panel(model, lu, SWITCH, ansi=True), 2),
        ("recovered", u.render_recovered_panel(
            "2026-07-11 03:14", 42, False, True, PATHS[3] + r"\history\audio", RETRY,
            ansi=True), 1),
        ("noapi", u.render_noapi_panel(
            [("SONIOX_API_KEY", ["soniox-live"])], [], PATHS[1], ansi=True), 0),
        ("no_speech", u.render_no_speech(OPEN, ansi=True), 1),   # #159: open-history hint
        ("already_running", u.render_already_running(ansi=True), 0),   # #166: no hotkey embed
        # #340: the panel's whole point is naming the lost combos, so it spells
        # the lead out once per row -- and nowhere else.
        ("hotkeys_stolen/one", u.render_hotkeys_stolen(
            STOLEN_ONE, ansi=True), 1),
        ("hotkeys_stolen/two", u.render_hotkeys_stolen(
            STOLEN_TWO, ansi=True), 2),
        ("keyless", u.render_keyless_notice("Ctrl+Alt+G", ansi=True), 1),   # #200
    ]
    for name, lines, expected in cases:
        n = strip("".join(lines)).count("Ctrl+Alt")
        if n != expected:
            _record(f"Ctrl+Alt count: {name} has {n}, expected {expected}")


# ---- #340 partial hotkey loss: verdict, placeholder, stolen-keys panel -------
VERDICT = "SOME KEYS INACTIVE - change in settings or other app and restart"


def check_shortfall_masthead():
    """The masthead a partial registration loss shows (#340): everything the
    normal one shows, minus the READY invitation, plus the placeholder where the
    stolen key would be.

    Measured as the DIFFERENCE against the normal masthead, which is the whole
    claim of the design: exactly two lines may change -- the verdict in READY's
    place and the one grid cell -- so the lead header, the three-column geometry,
    the anchors and the surviving keys are all pinned as unchanged without a
    second copy of any of them living here."""
    lu = lineup_for(DEFAULT_API)
    normal = [strip(ln) for ln in _masthead_with(lu)]
    short_lines = _masthead_with(lu, keys=pairs_lost(PAIRS, LOST_ONE),
                                 keys_inactive=True)
    short = [strip(ln) for ln in short_lines]
    if len(normal) != len(short):
        _record(f"shortfall masthead: line count {len(short)} != the normal "
                f"masthead's {len(normal)} -- the surface changed shape")
        return
    diffs = [i for i, (a, b) in enumerate(zip(normal, short)) if a != b]
    if len(diffs) != 2:
        _record(f"shortfall masthead: {len(diffs)} lines differ from the normal "
                f"masthead, expected exactly 2 (verdict + one key cell): "
                f"{[short[i] for i in diffs]}")
        return

    # The verdict, at READY's position and worded as the maintainer wrote it.
    vi = diffs[0]
    if short[vi][1:-1].rstrip() != "  " + VERDICT:
        _record(f"shortfall masthead: verdict line reads {short[vi]!r}")
    if "READY" in "".join(short):
        _record("shortfall masthead: still claims READY somewhere (D-004)")
    if f"\x1b[{u.BOLD};{u.YELLOW}m{VERDICT.split(' -')[0]}" not in short_lines[vi]:
        _record(f"shortfall masthead: the verdict tag is not bold yellow: "
                f"{short_lines[vi]!r}")
    if short_lines[vi].count("\x1b") != 2:      # the tag's open + reset, nothing else
        _record(f"shortfall masthead: the verdict's remainder is styled: "
                f"{short_lines[vi]!r}")

    # The key cell: one column, the placeholder, on the very key the loss took.
    gi = diffs[1]
    cols = [c for c, (a, b) in enumerate(zip(normal[gi], short[gi])) if a != b]
    bare = combo_for(DEFAULT_HOTKEYS, sorted(LOST_ONE)[0]).rpartition("+")[2]
    if len(cols) != 1:
        _record(f"shortfall masthead: the grid row differs in {len(cols)} columns, "
                f"expected the one key cell: {normal[gi]!r} / {short[gi]!r}")
    elif (short[gi][cols[0]], normal[gi][cols[0]]) != (u.LOST_KEY_GLYPH, bare):
        _record(f"shortfall masthead: cell {cols[0]} reads "
                f"{short[gi][cols[0]]!r} where {bare!r} was, expected the "
                f"placeholder {u.LOST_KEY_GLYPH!r}")
    if f"\x1b[{u.BOLD};{u.YELLOW}m{u.LOST_KEY_GLYPH}" not in short_lines[gi]:
        _record(f"shortfall masthead: the placeholder is not bold yellow: "
                f"{short_lines[gi]!r}")

    # #311 by hand: the flag is neutral in the stress sweep (see _STRESS_NEUTRAL),
    # so this is the one place that holds it to picking between two renderings --
    # on the plain twin, where a difference that lives only in colour would not
    # count.
    off = "\n".join(_masthead_with(lu, ansi=False))
    on = "\n".join(_masthead_with(lu, keys_inactive=True, ansi=False))
    if off == on:
        _record("shortfall masthead: keys_inactive renders the same screen either "
                "way -- the flag no longer picks between READY and the verdict")

    # The keyless first run with a stolen key (#200 + #340): both yellow lines
    # stand, each saying its own thing, and the placeholder is in the grid.
    both = _masthead_with(lineup_keyed(None, set()), keys=pairs_lost(PAIRS, LOST_ONE),
                          guidance=GUIDANCE, keys_inactive=True)
    text = strip("\n".join(both))
    for want in (VERDICT, GUIDANCE, u.LOST_KEY_GLYPH):
        if want not in text:
            _record(f"keyless+shortfall masthead: {want!r} missing -- the two "
                    f"startup verdicts do not compose")
    for ansi in (True, False):
        check_block("masthead/keyless+shortfall", _masthead_with(
            lineup_keyed(None, set()), keys=pairs_lost(PAIRS, LOST_ONE),
            guidance=GUIDANCE, keys_inactive=True, ansi=ansi), ansi=ansi)


def check_hotkeys_stolen_panel():
    """The panel that names the lost combos (#340): the singular/plural wording,
    one row per lost key with the KEYS grid's own label, the real combo in bold --
    never the placeholder, which is the whole difference between this surface and
    the others -- and the widest legal combo still named in full."""
    cases = [
        ("one", STOLEN_ONE, "OTHER APP STOLE OUR HOTKEY.", "This key won't work:",
         "rebind the key in Settings or in the other app, then restart"),
        ("two", STOLEN_TWO, "OTHER APP STOLE OUR HOTKEYS.", "These keys won't work:",
         "rebind the keys in Settings or in the other app, then restart"),
    ]
    for label, lost, tag, head, what in cases:
        lines = u.render_hotkeys_stolen(lost, ansi=True)
        text = strip("\n".join(lines))
        for want in (tag, head, what):
            if want not in text:
                _record(f"hotkeys_stolen/{label}: {want!r} missing: {text!r}")
        if "WHAT NOW" not in text:
            _record(f"hotkeys_stolen/{label}: no WHAT-NOW zone")
        # top + headline + one row per lost key + zone + what + bottom
        if len(lines) != len(lost) + 5:
            _record(f"hotkeys_stolen/{label}: {len(lines)} lines for {len(lost)} "
                    f"lost key(s) -- the panel no longer grows by one row each")
        if u.LOST_KEY_GLYPH in text:
            _record(f"hotkeys_stolen/{label}: shows the placeholder -- this panel "
                    f"exists to NAME the combos the other surfaces hide")
        for name, combo in lost:
            if u.KEY_LABELS[name] not in text:
                _record(f"hotkeys_stolen/{label}: {name} is not labelled "
                        f"{u.KEY_LABELS[name]!r} -- the grid's wording is the one "
                        f"wording (#340)")
            if f"\x1b[{u.BOLD}m{combo}\x1b[0m" not in "".join(lines):
                _record(f"hotkeys_stolen/{label}: {combo!r} is not the bold token "
                        f"of its row")

    # D-029: a toggle partner has no registration of its own, so it is lost with
    # start_recording -- two dead actions on one combo, and the panel says so
    # twice rather than hiding one of them.
    pair = [("start_recording", MAX_COMBO), ("stop_recording_clipboard", MAX_COMBO)]
    lines = u.render_hotkeys_stolen(pair, ansi=True)
    text = strip("\n".join(lines))
    if text.count(MAX_COMBO) != 2:
        _record(f"hotkeys_stolen/toggle-pair: the shared combo is named "
                f"{text.count(MAX_COMBO)}x, expected once per dead action (D-029)")
    if "..." in text:
        _record(f"hotkeys_stolen: the widest legal combo {MAX_COMBO!r} is "
                f"truncated: {text!r}")
    for ansi in (True, False):
        check_block("hotkeys_stolen/max", u.render_hotkeys_stolen(pair, ansi=ansi),
                    ansi=ansi)


def check_glyph_on_strips():
    """The placeholder reaches every surface that offers a key, not just the grid
    (#340) -- the strips, the footers and the prose the app builds from _show.
    Framed, plain-twinned and charset-checked on each, since the glyph is the one
    non-CP437 character the renderer emits."""
    fixtures = [
        # one stop lost: the lead survives on the living combos, the flow line
        # carries the placeholder in its cell
        ("rec/lost", u.render_rec_strip, dict(stops=pairs_lost(REC_STOPS, LOST_ONE))),
        # both of this strip's stops lost: nothing is left to derive a lead from,
        # so it falls back to the cell form with two placeholders
        ("waiting/all-lost", u.render_waiting_strip,
         dict(seq=12, chars=184, stops=pairs_lost(WAIT_STOPS, WAIT_ACTIONS))),
        ("ok/footer-lost", u.render_ok_strip,
         dict(seq=12, chars=184, sent=False, model_label="Soniox Live",
              footer=pairs_lost(FOOTER, {"switch_api"}))),
        # prose: the sentence names the placeholder where it would name a combo
        ("saved/lost", u.render_saved_strip,
         dict(duration=12.3, retry_key=u.LOST_KEY_GLYPH)),
    ]
    for name, fn, kw in fixtures:
        rendered = {}
        for ansi in (True, False):
            lines = fn(ansi=ansi, **kw)
            check_block(name, lines, ansi=ansi,
                        red_key=name.partition("/")[0])
            rendered[ansi] = [strip(ln) for ln in lines]
        if u.LOST_KEY_GLYPH not in "".join(rendered[True]):
            _record(f"{name}: the placeholder never reached the surface")
        # The plain twin carries the stand-in in the very cells the glyph took.
        # By column, not by substring: the stand-in is "-", which every framed
        # plain line already holds from its own border, so a substring check
        # here could never go red.
        for i, (a, p) in enumerate(zip(rendered[True], rendered[False])):
            bad = [c for c, ch in enumerate(a) if ch == u.LOST_KEY_GLYPH
                   and p[c:c + 1] != u.LOST_KEY_GLYPH_ASCII]
            if bad:
                _record(f"{name}[{i}]: plain twin reads "
                        f"{[p[c:c + 1] for c in bad]} in the placeholder's "
                        f"column(s) {bad}, expected {u.LOST_KEY_GLYPH_ASCII!r}: "
                        f"{p!r}")
        twin(name, fn, **kw)

    # Styled like the grid's, wherever a key token is rendered.
    rec = "".join(u.render_rec_strip(pairs_lost(REC_STOPS, LOST_ONE), ansi=True))
    if f"\x1b[{u.BOLD};{u.YELLOW}m{u.LOST_KEY_GLYPH}" not in rec:
        _record("rec/lost: the placeholder is not bold yellow on the strip")
    # ... and the surviving stops keep the lead the loss did not touch.
    if "Ctrl+Alt +" not in strip(rec):
        _record(f"rec/lost: the strip lost its #115 lead over one stolen combo: "
                f"{strip(rec)!r}")


def check_failed_reason_block():
    """#159: the FAILED reason block says why -- CYAN (never the masthead-exclusive
    ACCENT), L1 left-anchored / L2 right-anchored, auth points at Settings (not
    [AUTH]/.env or the Start menu), an uncategorized failure keeps the generic
    hint, and the inconclusive flag shows 'came back empty' over the raw category,
    its second line the service-error step (#334)."""
    model = "Soniox Live"

    def render(**kw):
        return u.render_transcription_failed(
            12, model, FFOOTER, SETTINGS, ansi=True, **kw)

    # Every categorized reason renders a CYAN two-line block, never ACCENT.
    for reason in ("no-connection", "service-error", "rate-limited", "auth", "no-credit"):
        joined = "".join(render(reason=reason, provider="Soniox"))
        if ACC in joined:
            _record(f"failed/{reason}: reason block used ACCENT (masthead-exclusive)")
        codes = re.findall(r"\x1b\[([0-9;]+)m", joined)
        if not any("36" in c.split(";") for c in codes):
            _record(f"failed/{reason}: reason block is not CYAN (SGR 36)")

    # Provider token is interpolated (short form, never the long display name).
    groq = strip("".join(render(reason="no-connection", provider="Groq")))
    if "Groq" not in groq:
        _record(f"failed: provider token not interpolated: {groq!r}")

    # auth points at Settings, not [AUTH] / .env / the Start menu, and shows the key
    # message -- a rejected key is a conclusive verdict, never the inconclusive 'came
    # back empty' (#159: auth is never marked inconclusive, so it keeps its own guidance).
    auth = strip("".join(render(reason="auth", provider="Soniox")))
    if "Settings" not in auth:
        _record("failed/auth: does not mention Settings")
    if "[AUTH]" in auth or ".env" in auth or "Start menu" in auth:
        _record(f"failed/auth: references a stale signpost: {auth!r}")
    if "turned down the API key" not in auth:
        _record("failed/auth: did not show the auth key message")
    if "came back empty" in auth:
        _record("failed/auth: showed the inconclusive message instead of the auth reason")

    # #179: no-credit (402) shows its own credits block + top-up WHAT-NOW, provider
    # interpolated, and -- like auth -- is a conclusive verdict, never the
    # inconclusive 'came back empty' line when inconclusive=False.
    credit = strip("".join(render(reason="no-credit", provider="Soniox")))
    if "out of credit" not in credit:
        _record("failed/no-credit: did not state the account is out of credit")
    if f"top up, then press {RETRY}" not in credit:
        _record("failed/no-credit: WHAT-NOW does not offer the top-up step")
    if "credit to your Soniox account" not in credit:
        _record("failed/no-credit: does not name the Soniox account for the top-up")
    if "came back empty" in credit:
        _record("failed/no-credit: showed the inconclusive message instead of the credits reason")
    if ".env" in credit or "config.py" in credit:
        _record(f"failed/no-credit: references a stale signpost: {credit!r}")
    # provider interpolated into the credits lines (a Groq 402 must not say "Soniox
    # account"). The footer's model: line still shows the selected engine, so check
    # the account-token forms specifically rather than any "Soniox" substring.
    groq_credit = strip("".join(render(reason="no-credit", provider="Groq")))
    if "credit to your Groq account" not in groq_credit or "Soniox account" in groq_credit:
        _record(f"failed/no-credit: provider token not interpolated in the top-up line: {groq_credit!r}")

    # None reason -> no reason block, generic retry hint retained.
    none_lines = strip("".join(render()))
    if "retry this recording" not in none_lines:
        _record("failed/None: lost the generic retry hint")
    if "came back empty" in none_lines or "Wi-Fi" in none_lines:
        _record("failed/None: rendered a reason block for an uncategorized failure")

    # inconclusive -> 'came back empty' over the raw category, paired with a
    # transient reason (no-connection). auth is excluded upstream (#159), so it is
    # not the example here -- the worker never marks a rejected key inconclusive.
    inc = strip("".join(render(reason="no-connection", provider="Soniox", inconclusive=True)))
    if "came back empty" not in inc:
        _record("failed/inconclusive: did not show the 'came back empty' message")
    if "reach the Soniox server" in inc or "Wi-Fi" in inc:
        _record("failed/inconclusive: showed the raw category instead of inconclusive")
    # #334: the second line is the service-error step. A Soniox 400 reject lands
    # here through the empty live lane, where the old silence guess pointed away
    # from the cause and promised a retry that could only fail again. Pinned as a
    # literal, not as equality with the service-error row: rewording that row must
    # stay a decision about this line too, not drag it along silently.
    if "Retry, wait, ...investigate -- or just switch the model" not in inc:
        _record("failed/inconclusive: second line is not the retry/wait/switch step (#334)")

    # L1 left-anchored at col 2, L2 right-anchored with a 2-cell margin.
    lines = render(reason="no-connection", provider="Soniox")
    l1, l2 = strip(lines[2]), strip(lines[3])
    if l1[1:3] != "  " or l1[3] == " ":
        _record(f"failed L1 not left-anchored at col 2: {l1!r}")
    inner = l2[1:-1]
    if not (inner.endswith("  ") and inner[-3] != " "):
        _record(f"failed L2 not right-anchored (2-cell margin): {l2!r}")


def check_no_speech_open_key_width():
    """#159/#55: the NO SPEECH open-history hint embeds the full open_history combo.
    An unusually long #55 override must not push the framed line past the 70-cell
    panel width -- the embed is truncate_end-guarded like every other variable embed
    in the module. check_block flags any framed line whose length != W."""
    long_open = "Ctrl+Shift+Alt+F12"   # a pathologically long #55 override
    for ansi in (True, False):
        check_block("no_speech_long_open",
                    u.render_no_speech(long_open, ansi=ansi),
                    ansi=ansi)


def check_strip_structure():
    """#115 strip key lines: one `Ctrl+Alt + ` lead, first key at column 14, no
    lead-in labels; the OK strip's model sits on its own line."""
    lead = f"  {KEY_PREFIX} +  "
    if len(lead) != 14:
        _record(f"strip lead is {len(lead)} cols, expected 14 (shipped Ctrl+Alt prefix)")
    rec = u.render_rec_strip(REC_STOPS, ansi=True)
    ok = u.render_ok_strip(12, 184, False, "Soniox Live", FOOTER,
                           ansi=True)
    waiting = u.render_waiting_strip(12, 184, WAIT_STOPS, ansi=True)
    for name, lines in (("rec", rec), ("ok", ok), ("waiting", waiting)):
        joined = strip("".join(lines))
        for label in ("stop:", "or:", "insert:", "retry:"):
            if label in joined:
                _record(f"{name}: stale lead-in label {label!r}")
        # D-019 retired the two long strip words; a regression would read fine
        # but break the widest-case flow-line measurement (67 of 68 cells).
        for stale in ("keep for later", "type text"):
            if stale in joined:
                _record(f"{name}: stale strip word {stale!r}")
        keyline = next((strip(ln) for ln in lines if f"{KEY_PREFIX} +" in strip(ln)), None)
        if keyline is None:
            _record(f"{name}: no Ctrl+Alt key line")
            continue
        inner = keyline[1:-1]
        if not inner.startswith(lead):
            _record(f"{name}: key line lead wrong: {inner[:16]!r}")
        elif inner[len(lead)] == " ":
            _record(f"{name}: first key not at column {len(lead)}: {inner[:18]!r}")
    okj = [strip(ln) for ln in ok]
    if not any(s[1:].strip().startswith("model: Soniox Live") for s in okj):
        _record("ok: missing a dedicated 'model:' line")
    if any(("model:" in s) and (f"{KEY_PREFIX} +" in s) for s in okj):
        _record("ok: model and keys are not split onto separate lines")


# ---- #7 typed-insert cap: the OK/typing annotation + the CAPPED strip ---------
def check_typed_cap_surfaces():
    """#7: the OK/typing strip shows the ceiling beside the char count and drops
    the seq block; the CAPPED strip is a calm YELLOW success-with-notice (never
    red), naming the clipboard key and history, framed at full width."""
    model = "Soniox Live"

    ok = u.render_ok_strip(12, 3990, False, model, FOOTER,
                           mode="typing", cap=4000, ansi=True)
    joined = strip("".join(ok))
    if "typed at the cursor" not in joined:
        _record("ok/typing: headline is not 'typed at the cursor'")
    if "(max 4,000)" not in joined:
        _record("ok/typing: missing the '(max 4,000)' annotation")
    row1 = strip(ok[2])   # top border, +1 headroom line, then the OK row
    if "seq " in row1:
        _record(f"ok/typing: the typed strip still carries a seq block: {row1!r}")

    cap = u.render_typed_capped(4000, 999999, PASTE, model, FOOTER, ansi=True)
    joinedc = "".join(cap)
    codes = re.findall(r"\x1b\[([0-9;]+)m", joinedc)
    if not any("33" in c.split(";") for c in codes):
        _record("typed_capped: CAPPED tag is not yellow (SGR 33)")
    if any("31" in c.split(";") for c in codes):
        _record("typed_capped: carries red (SGR 31) -- a cap is a success, not an error")
    txt = strip(joinedc)
    for want, label in (("CAPPED", "the CAPPED tag"), ("history", "history"),
                        (f"{PASTE} pastes", "the paste key, named in full")):
        if want not in txt:
            _record(f"typed_capped: does not carry {label}: {txt!r}")
    for ln in cap:
        v = strip(ln)
        if v and len(v) != u.W:
            _record(f"typed_capped framed line != {u.W}: {v!r}")


# ---- D-019 key tables, derived budgets, prefix parity ------------------------
def check_key_tables_and_budgets():
    """The renderer's key copy is keyed by action name, so it must cover exactly
    the actions config ships (`console_ui` cannot import them); the cell budgets
    are derived at import, not hardcoded; and `_display_prefix` -- the deliberate
    twin of `hotkey_parse.common_prefix` this module may not import -- agrees
    with the original on formatted combos."""
    if set(u.KEY_LABELS) != set(DEFAULT_HOTKEYS):
        _record(f"KEY_LABELS keys != DEFAULT_HOTKEYS: "
                f"{set(u.KEY_LABELS) ^ set(DEFAULT_HOTKEYS)}")
    # A subset on purpose: open_settings / test_transcription appear on no strip
    # or footer. A missing word a surface DOES need is a KeyError in its fixture.
    if not set(u.KEY_WORDS) <= set(DEFAULT_HOTKEYS):
        _record(f"KEY_WORDS carries unknown action names: "
                f"{set(u.KEY_WORDS) - set(DEFAULT_HOTKEYS)}")
    # The footer's four actions live here now (#290): each must carry a word, or
    # the footer raises mid-render instead of showing a key.
    footer_names = set(u.FOOTER_ACTIONS) | set(u.FOOTER_ACTIONS_RETRY)
    if not footer_names <= set(u.KEY_WORDS):
        _record(f"FOOTER_ACTIONS names without a KEY_WORDS entry: "
                f"{footer_names - set(u.KEY_WORDS)}")
    # ...and their sequence is the #115 reading order, pinned as a value. Not the
    # second copy D-019 forbids: nothing here BUILDS a footer from these literals
    # -- footer_for reads console_ui's own tuples, so a reorder still reaches every
    # surface at once. The pin only makes the ladder say so instead of agreeing
    # with itself, exactly as KEY_BUDGET below is pinned against its derivation.
    if (tuple(u.FOOTER_ACTIONS), tuple(u.FOOTER_ACTIONS_RETRY)) != (
            ("start_recording", "open_history", "switch_api", "exit_program"),
            ("start_recording", "retry_last_failed", "switch_api", "exit_program")):
        _record(f"the #115 footer reading order moved -- record . history/retry . "
                f"model . quit is a D-019 decision, not a refactor: "
                f"{tuple(u.FOOTER_ACTIONS)} / {tuple(u.FOOTER_ACTIONS_RETRY)}")

    # Derived values, pinned: a copy change that moves them must be a decision.
    if u.KEY_BUDGET != 13:
        _record(f"KEY_BUDGET is {u.KEY_BUDGET}, expected the derived 13")
    three = u._cell_budget(u.KEY_LABELS.values(), 3)
    if three != 1:
        _record(f"three-column key budget is {three}, expected the derived 1")
    # ...and derived in the source, not merely equal to the derivation today. A
    # literal `KEY_BUDGET = 13` passes every value comparison -- including one
    # against _cell_budget itself -- until a grid label grows and the global
    # budget silently drifts from the geometry it is supposed to be. D-019 names
    # "a hardcoded cell budget" on its do-not-reintroduce list, so read the module.
    assign = next((n.value for n in ast.parse(
        Path(u.__file__).read_text(encoding="utf-8")).body
        if isinstance(n, ast.Assign) and len(n.targets) == 1
        and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "KEY_BUDGET"),
        None)
    if not (isinstance(assign, ast.Call) and isinstance(assign.func, ast.Name)
            and assign.func.id == "_cell_budget"):
        _record("console_ui.py: KEY_BUDGET is not a _cell_budget(...) call -- the one "
                "key-column budget must be derived from the grid at import, never "
                "written down (D-019)")

    for combos in (["ctrl+alt+w", "ctrl+alt+a"],          # one shared prefix
                   ["ctrl+alt+w", "ctrl+shift+a"],        # mixed prefixes
                   ["f9", "ctrl+alt+a"],                  # a bare key mixed in
                   ["ctrl+alt+shift+win+f24"],            # a single long combo
                   ["f9", "f10"]):                        # bare keys only
        want = common_prefix(combos)
        want = format_combo(want) if want is not None else None
        got = u._display_prefix([format_combo(c) for c in combos])
        if got != want:
            _record(f"_display_prefix{combos} -> {got!r}, common_prefix says {want!r}")

    # #340: the one place the twin above is deliberately NOT mirrored -- the
    # placeholder is a renderer token, never a combo, so it stays out of the
    # derivation. Counted in, its empty prefix would read as a bare key and one
    # stolen combo would strip every surviving key of its lead: a 3-column grid
    # of bare letters would fall back to 2 columns of full combos, the whole
    # masthead re-laid over one lost key. What stays true is that the glyph
    # cannot invent a lead either -- with no live combo left, or with a mix
    # beside it, there is still none.
    glyph = u.LOST_KEY_GLYPH
    for combos, want in (([glyph, "Ctrl+Alt+A", "Ctrl+Alt+D"], "Ctrl+Alt"),
                         ([glyph, "Ctrl+Alt+A"], "Ctrl+Alt"),
                         ([glyph, "F9", "Ctrl+Alt+A"], None),
                         ([glyph], None),
                         ([glyph, glyph], None)):
        got = u._display_prefix(combos)
        if got != want:
            _record(f"_display_prefix{combos} -> {got!r}, expected {want!r} -- the "
                    f"lost-key placeholder must not take part in the lead (#340)")


# ---- D-019 cell geometry: the grid under override schemes --------------------
def _bold_tokens(lines):
    """The key tokens of a render: the pure-bold spans (tags carry a colour too)."""
    return re.findall(r"\x1b\[1m([^\x1b]*)\x1b", "".join(lines))


def _cell_columns(line):
    """Visible start columns of the key cells in one rendered row: the bold key
    token, or the unstyled `[...]+` artifact standing in front of it. Read off
    the render, so the alignment check does not restate the cell formula."""
    visible, cols, i = "", [], 0
    while i < len(line):
        m = _SGR.match(line, i)
        if m:
            if m.group(0) == f"\x1b[{u.BOLD}m":
                cols.append(len(visible))
            i = m.end()
        else:
            visible += line[i]
            i += 1
    pre = u.ELLIPSIS + "+"
    return [c - len(pre) if visible[:c].endswith(pre) else c for c in cols]


def check_grid_schemes():
    """The KEYS grid under override schemes it must survive: the settings app's
    own F-keys preset, a single bare-F-key rebind, a three-modifier scheme (the
    `[...]` rule), a pathological 22-cell one, and all-F-keys under one lead --
    two columns each, aligned, framed at full width, nothing truncated."""
    lineup = lineup_for(DEFAULT_API)

    def grid_for(name, scheme, columns=2):
        """Render a whole masthead on `scheme` (framed, both ansi states, twin),
        then return its grid rows -- asserting that every action has its cell and
        that every row puts its cells at the same columns: the uniform cell
        width, read off the render rather than restated from the formula. Only
        the last row may be shorter, by exactly what the action count leaves
        over, and it too starts at the first column. READY line and MODEL header
        come from the same scheme, so (d) is also the width check for the widest
        headers a legal scheme can produce."""
        pairs = pairs_for(scheme)
        kw = dict(lineup=lineup, keys=pairs, history_path=PATHS[1] + r"\history",
                  switch_key=combo_for(scheme, "switch_api"),
                  start_key=combo_for(scheme, "start_recording"),
                  with_wordmark=False)
        for ansi in (True, False):
            check_block(name, u.render_masthead(ansi=ansi, **kw), ansi=ansi)
        twin(name, u.render_masthead, **kw)
        rows = u._keys_grid_lines(pairs, u._display_prefix([c for _, c in pairs]), True)
        starts = [_cell_columns(r) for r in rows]
        want = [starts[0][:len(pairs[i:i + columns])]
                for i in range(0, len(pairs), columns)]
        if len(rows) != len(want):
            _record(f"{name}: {len(rows)} grid rows, expected {len(want)}")
        if starts != want or len(starts[0]) != columns:
            _record(f"{name}: cells not aligned in {columns} columns: {starts}")
        return rows

    # (a) the settings app's F-keys preset: mixed prefixes, every combo within
    #     the key-column budget (widest: Ctrl+Alt+F10 = 12), so nothing shortens.
    rows = grid_for("grid/fkeys-preset", settings_io.PRESET_FKEYS)
    if u.ELLIPSIS in strip("".join(rows)):
        _record("grid/fkeys-preset: shortened a combo that fits the budget")

    # (b) one bare-F-key rebind -- the realistic #55 case that costs the lead.
    rows = grid_for("grid/f9-override", dict(DEFAULT_HOTKEYS, start_recording="f9"))
    joined = strip("".join(rows))
    if u.ELLIPSIS in joined or "Ctrl+Alt+W" in joined:
        _record(f"grid/f9-override: unexpected shortening or a stale key: {joined!r}")

    # (c) three modifiers on all actions but one bare key: no lead, and every
    #     16-cell combo shortens -- with only the key token bold ([...] is a
    #     renderer artifact, not part of the key).
    three = {n: ("f9" if n == "start_recording"
                 else "ctrl+alt+shift+" + v.rpartition("+")[2])
             for n, v in DEFAULT_HOTKEYS.items()}
    rows = grid_for("grid/three-modifiers", three)
    ansi_joined = "".join(rows)
    if f"{u.ELLIPSIS}+\x1b[1m" not in ansi_joined:
        _record("grid/three-modifiers: expected shortened keys with only the key token bold")
    if f"\x1b[1m{u.ELLIPSIS}" in ansi_joined:
        _record("grid/three-modifiers: the [...] artifact is styled as part of the key")

    # (d) pathological: a four-modifier lead with multi-cell bare keys (22-cell
    #     combos). Illegal as a config -- every action on one combo -- but a
    #     legitimate renderer stress: two columns of bare keys under the lead.
    rows = grid_for("grid/four-modifier-lead",
                    {n: ("ctrl+alt+shift+win+u" if n == "exit_program"
                         else "ctrl+alt+shift+win+f24") for n in DEFAULT_HOTKEYS})
    if u.ELLIPSIS in strip("".join(rows)):
        _record("grid/four-modifier-lead: shortened a bare key under a lead")

    # (e) Ctrl+Alt+F1 upwards, one per action: one lead, but 3-cell bare keys ->
    #     two columns, not three (the column count follows the geometry, not the lead).
    rows = grid_for("grid/fkeys-under-lead",
                    {n: f"ctrl+alt+f{i + 1}" for i, n in enumerate(DEFAULT_HOTKEYS)})
    joined = strip("".join(rows))
    if "Ctrl+Alt" in joined or f"F{len(DEFAULT_HOTKEYS)}" not in joined:
        _record(f"grid/fkeys-under-lead: keys are not bare under the lead: {joined!r}")


# ---- D-019 REC / WAITING on the pair contract --------------------------------
def check_strip_pairs():
    """The two strips the pair contract reaches in this step: the shipped flow
    form word for word, the aligned cell form under a rebound scheme (where the
    old code showed the same wrong key three times), and the width fallback."""
    rec = [strip(ln) for ln in u.render_rec_strip(REC_STOPS, ansi=True)]
    want = ["  Ctrl+Alt +  A paste   D paste+Enter   Y keep only",
            "              H type   X cancel   P pause/resume"]
    got = [ln[1:-1].rstrip() for ln in rec[3:5]]   # the two key lines
    if got != want:
        _record(f"rec strip: {got!r} != the canonical {want!r}")
    waiting = [strip(ln) for ln in u.render_waiting_strip(12, 184, WAIT_STOPS, ansi=True)]
    if waiting[3][1:-1].rstrip() != "  Ctrl+Alt +  A paste   H type":
        _record(f"waiting strip: {waiting[3][1:-1].rstrip()!r} != the canonical form")

    # Rebound to the settings app's F-keys preset: aligned cells with full,
    # DIFFERENT combos. Before D-019 this rendered `F10 type  F10 paste
    # F10 paste+Enter` -- three keys, one letter, two of them wrong.
    stops = pairs_for(settings_io.PRESET_FKEYS, REC_ACTIONS)
    lines = u.render_rec_strip(stops, ansi=True)
    for ansi in (True, False):
        check_block("rec/fkeys-preset", u.render_rec_strip(stops, ansi=ansi), ansi=ansi)
    twin("rec/fkeys-preset", u.render_rec_strip, stops=stops)
    tokens = _bold_tokens(lines)
    if len(tokens) != len(stops):
        _record(f"rec/fkeys-preset: {len(tokens)} key tokens for {len(stops)} keys")
    if len(set(tokens)) != len(tokens):
        _record(f"rec/fkeys-preset: two keys render the same token: {tokens}")
    # top border, headroom, REC head, 3 cell rows for 6 keys, bottom border
    if len(lines) != 7:
        _record(f"rec/fkeys-preset: {len(lines)} lines, expected 7 (3 cell rows)")
    # [...] may only ever stand in a key column, i.e. immediately before a token.
    joined = "".join(lines)
    if joined.count(u.ELLIPSIS) != joined.count(f"{u.ELLIPSIS}+\x1b[1m"):
        _record("rec/fkeys-preset: an ELLIPSIS outside a key column")

    # The flow line does not fit: a four-modifier lead plus wide keys. A config can
    # reach this since #325 (NumDec under that lead); the fixture stays synthetic,
    # with keys no table knows -- the renderer measures, it never parses.
    wide = [(n, "Ctrl+Alt+Shift+Win+F24" + str(i))
            for i, (n, _) in enumerate(REC_STOPS)]
    lines = u.render_rec_strip(wide, ansi=True)
    for ansi in (True, False):
        check_block("rec/lead-too-wide", u.render_rec_strip(wide, ansi=ansi), ansi=ansi)
    twin("rec/lead-too-wide", u.render_rec_strip, stops=wide)
    if any("Ctrl+Alt+Shift+Win +" in strip(ln) for ln in lines):
        _record("rec/lead-too-wide: rendered a flow line that does not fit the frame")
    if not all(t.startswith("F24") for t in _bold_tokens(lines)):
        _record(f"rec/lead-too-wide: expected [...]-shortened keys, got {_bold_tokens(lines)}")


def check_paused_strip():
    """The paused recording strip (#350, D-034), measured as the DIFFERENCE against
    the running one, as check_shortfall_masthead does for its masthead: exactly the
    header line changes. The key list is therefore the one pinned above, the key
    that resumes included. The header is pinned as a value: it is the only thing
    telling a user that what they say now is not kept."""
    for sname, scheme in FOOTER_SCHEMES.items():
        stops = pairs_for(scheme, REC_ACTIONS)
        running = u.render_rec_strip(stops, ansi=True)
        paused = u.render_rec_strip(stops, paused=True, ansi=True)
        diffs = [i for i, (a, b) in enumerate(zip(running, paused)) if a != b]
        if len(running) != len(paused) or diffs != [2]:   # border, headroom, header
            _record(f"rec/paused [{sname}]: lines {diffs} differ from the running "
                    f"strip ({len(paused)} vs {len(running)} lines), expected only "
                    f"the header")
            continue
        head = paused[2]
        if strip(head)[1:-1].rstrip() != "  PAUSED  nothing is being recorded":
            _record(f"rec/paused [{sname}]: header reads {strip(head)!r}")
        if (f"\x1b[{u.BOLD};{u.YELLOW}mPAUSED\x1b[0m" not in head
                or head.count("\x1b") != 2):       # the tag's open + reset, nothing else
            _record(f"rec/paused [{sname}]: the PAUSED tag alone must be styled, bold "
                    f"yellow: {head!r}")


# ---- D-019 the footers and panels under rebound schemes (#277) --------------
FOOTER_SCHEMES = {
    "shipped": DEFAULT_HOTKEYS,
    "fkeys-preset": settings_io.PRESET_FKEYS,
    "f9-override": dict(DEFAULT_HOTKEYS, start_recording="f9"),
    # Four modifiers on F-keys: the retry footer's flow line still fits (67 of 68
    # cells) while the history one (69) does not -- the derived fallback, pinned
    # in check_footer_lead_fallback below.
    "four-modifier": {n: ("ctrl+alt+shift+win+u" if n == "exit_program"
                          else "ctrl+alt+shift+win+f24") for n in DEFAULT_HOTKEYS},
}
# The prose each panel must spell out in full, per surface -- {r}/{s}/{p}/{g} are
# the scheme's retry / switch / paste / settings combos. Every one of these fits the guard budget
# for any legal combo, so a truncation can never hide a miss.
PROSE = {
    "typed_capped": ["full text kept in history -- {p} pastes"],
    "device_loss": ["reconnect the microphone, then press {r}"],
    "saved": ["next start: press {r}"],
    "recovered": ["once hotkeys work, press {r}"],
    "failed/None": ["press {r} to retry this recording", "or switch the model ({s})"],
    "failed/no-credit": ["top up, then press {r}"],
    "failed/auth": ["fix the key in Settings ({g})"],
    "switch_failed": ["add another key in Settings ({g})"],
    "keyless": ["enter an API key in Settings ({g})"],
}


def _key_tokens(lines):
    """The keys as a box shows them: each bold token, carrying the unstyled
    `[...]+` artifact in front of it where the renderer shortened one. Read off
    the render, so this does not restate the shortening rule."""
    out, pre = [], u.ELLIPSIS + "+"
    for ln in lines:
        visible, i = "", 0
        while i < len(ln):
            m = _SGR.match(ln, i)
            if m:
                if m.group(0) == f"\x1b[{u.BOLD}m":
                    tok = ln[m.end():ln.index("\x1b", m.end())]
                    out.append(pre + tok if visible.endswith(pre) else tok)
                i = m.end()
            else:
                visible += ln[i]
                i += 1
    return out


def check_footer_schemes():
    """Every key-bearing footer surface under the schemes it must survive: the
    shipped one, the settings app's own F-keys preset (where the old code showed
    `F8` for both `Shift+F8` and `Ctrl+F8` -- the bug #277 closed), a single bare
    F-key rebind, and a four-modifier scheme. Per surface and scheme: framed at
    full width in both ansi states plus the plain twin, no two different combos
    rendering as the same key token, `[...]` only in key columns, and every prose
    line naming the full combo instead of a bare key."""
    model = "Soniox Live"
    for sname, scheme in FOOTER_SCHEMES.items():
        f, ff = footer_for(scheme), footer_for(scheme, retry=True)
        stops = pairs_for(scheme, WAIT_ACTIONS)
        rec_stops = pairs_for(scheme, REC_ACTIONS)
        r = combo_for(scheme, "retry_last_failed")
        sw = combo_for(scheme, "switch_api")
        pa = combo_for(scheme, "stop_recording_clipboard")
        se = combo_for(scheme, "open_settings")
        surfaces = [
            ("ok", "ok", u.render_ok_strip,
             dict(seq=12, chars=184, sent=False, model_label=model, footer=f), [f]),
            ("ok/typing", "ok", u.render_ok_strip,
             dict(seq=12, chars=184, sent=True, model_label=model, footer=f,
                  mode="typing", cap=4000), [f]),
            ("typed_capped", "typed_capped", u.render_typed_capped,
             dict(cap=4000, original_chars=30818, paste_key=pa, model_label=model,
                  footer=f), [f]),
            ("switch_failed", "switch_failed", u.render_switch_failed,
             dict(current_label=model, lineup=lineup_for(DEFAULT_API), switch_key=sw,
                  settings_key=se, missing=["SONIOX_API_KEY"]), []),
            ("keyless", "keyless", u.render_keyless_notice, dict(settings_key=se), []),
            ("mic_failed", "mic_failed", u.render_mic_failed,
             dict(model_label=model, footer=f), [f]),
            ("insert_failed", "insert_failed", u.render_insert_failed,
             dict(seq=12, stops=stops, model_label=model, footer=f), [stops, f]),
            ("device_loss", "device_loss", u.render_device_loss,
             dict(duration=12.0, model_label=model, footer=ff), [ff]),
            ("saved", "saved", u.render_saved_strip,
             dict(duration=12.3, retry_key=r), []),
            ("recovered", "recovered", u.render_recovered_panel,
             dict(when="2026-07-11 03:14", duration=42, clean_exit=False,
                  hotkeys_ok=False, audio_path=PATHS[3] + r"\history\audio",
                  retry_key=r), []),
            ("waiting", "waiting", u.render_waiting_strip,
             dict(seq=12, chars=184, stops=stops), [stops]),
            # REC renders the shared key-line helper with a 3/3 split, so the
            # generic key-list check below (which builds the one-line form) does
            # not apply -- its key tokens are pinned in check_strip_pairs, and the
            # paused form's as equal to them in check_paused_strip.
            ("rec", "rec", u.render_rec_strip, dict(stops=rec_stops), []),
            ("rec/paused", "rec/paused", u.render_rec_strip,
             dict(stops=rec_stops, paused=True), []),
        ]
        for reason in (None, *u._REASON_LINES):
            surfaces.append((f"failed/{reason}", "transcription_failed",
                             u.render_transcription_failed,
                             dict(seq=12, model_label=model, footer=ff,
                                  settings_key=se, reason=reason,
                                  provider="Soniox"), [ff]))
        for label, red, fn, kw, key_lists in surfaces:
            name = f"{label} [{sname}]"
            lines = fn(ansi=True, **kw)
            for ansi in (True, False):
                check_block(name, fn(ansi=ansi, **kw), ansi=ansi, red_key=red)
            twin(name, fn, **kw)

            # The key lists the box shows are the ones _key_lines renders, and no
            # two different combos may arrive as the same token (the #277 bug).
            # Exception, accepted in D-019: two over-budget combos ending on the
            # same key both shorten to `[...]+<key>`.
            inner = {strip(ln)[1:-1] for ln in lines}
            for pairs in key_lists:
                shown = u._key_lines(pairs, u.dline, True)
                for ln in shown:
                    if strip(ln)[1:-1] not in inner:
                        _record(f"{name}: key line {strip(ln)[1:-1]!r} is not in the render")
                tokens = _key_tokens(shown)
                if len(tokens) != len(pairs):
                    _record(f"{name}: {len(tokens)} key tokens for {len(pairs)} keys")
                    continue
                seen = {}
                for (_, combo), tok in zip(pairs, tokens):
                    if seen.setdefault(tok, combo) != combo and not tok.startswith(u.ELLIPSIS):
                        _record(f"{name}: {tok!r} stands for both {seen[tok]!r} and {combo!r}")

            joined = "".join(lines)
            if joined.count(u.ELLIPSIS) != joined.count(f"{u.ELLIPSIS}+\x1b[1m"):
                _record(f"{name}: an ELLIPSIS outside a key column")

            # Prose spells the combination out, and never offers a bare key.
            text = strip(joined)
            for want in PROSE.get(label, []):
                want = want.format(r=r, s=sw, p=pa, g=se)
                if want not in text:
                    _record(f"{name}: prose does not read {want!r}: {text!r}")
            for combo in (r, sw, pa):
                bare = combo.rpartition("+")[2]
                if bare == combo:
                    continue          # a bare-key binding: nothing to give away
                for form in (f"press {bare} ", f"press {bare},", f"model ({bare})"):
                    if form in text:
                        _record(f"{name}: prose offers the bare key {form!r}")


def check_footer_lead_fallback():
    """The footer's flow-line-or-cells switch, derived rather than special-cased:
    on a four-modifier F-key scheme the retry footer's line still fits the frame
    (67 of 68 cells) and keeps its #115 lead, while the history one (69) falls
    back to two aligned cell rows with the full combos."""
    scheme = FOOTER_SCHEMES["four-modifier"]
    lead = "  Ctrl+Alt+Shift+Win +  "
    hist = [strip(ln)[1:-1] for ln in
            u._footer_lines("Soniox Live", footer_for(scheme), u.sline, True)]
    retry = [strip(ln)[1:-1] for ln in
             u._footer_lines("Soniox Live", footer_for(scheme, retry=True), u.sline, True)]
    if len(hist) != 3 or any(lead in ln for ln in hist):
        _record(f"footer/four-modifier: the history footer kept a lead that does "
                f"not fit: {hist!r}")
    if len(retry) != 2 or not retry[1].startswith(lead):
        _record(f"footer/four-modifier: the retry footer lost its fitting lead: {retry!r}")


# ---- D-019 the app half, read as source (#277) ------------------------------
_APP = Path(__file__).resolve().with_name("thoughtborne.py")
_DERIVERS = {"partition", "rpartition", "split", "rsplit"}
_HANDOVERS = {"_show", "_pairs", "_footer_keys", "_lost_pairs"}


def _is_handover(node):
    """`self._show(...)` / `self._pairs(...)` / `self._footer_keys(...)` /
    `self._lost_pairs(...)` -- the four ways the app is allowed to produce a key
    for a renderer. The last is the #340 one, and the only one that deliberately
    does NOT go through _show: the stolen-keys panel names the combos the other
    surfaces replace with a placeholder, so it has to read them off HOTKEYS."""
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
            and node.func.attr in _HANDOVERS)


def _check_footer_order_from_console_ui(tree):
    """`thoughtborne._footer_keys` takes its four action names from
    console_ui.FOOTER_ACTIONS / _RETRY (#290) -- the module that renders the
    footer owns its order. An order written down here would be the second copy
    D-019 forbids, and no rendering check could see it: the fixtures build their
    footers from those same constants, so both sides would simply agree on
    nothing."""
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name == "_footer_keys"), None)
    if fn is None:
        _record("thoughtborne.py: _footer_keys is gone -- the footer order has no "
                "checked path from console_ui onto the surfaces left (D-019)")
        return
    read = {n.attr for n in ast.walk(fn) if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name) and n.value.id == "console_ui"}
    literal = any(isinstance(n, (ast.List, ast.Tuple))
                  and any(isinstance(e, ast.Constant) and isinstance(e.value, str)
                          for e in n.elts)
                  for n in ast.walk(fn))
    if read != {"FOOTER_ACTIONS", "FOOTER_ACTIONS_RETRY"} or literal:
        _record(f"thoughtborne.py:{fn.lineno}: _footer_keys no longer reads its four "
                f"action names from console_ui.FOOTER_ACTIONS/_RETRY -- an order "
                f"written down here is the second copy D-019 forbids")


def _check_pairs_iterates_hotkeys(tree):
    """`thoughtborne._pairs` -- the handover every key-bearing console surface is
    built from -- must return a comprehension straight over HOTKEYS, which
    inherits the canonical order by deepcopy. Anything in between (a sort, a
    second order) reorders the grid, both strips, the footers and every panel at
    once, and no rendering check can catch it: the renderers show whatever order
    they are handed, and the fixtures build their own from DEFAULT_HOTKEYS. So the
    order's app half is read as source, the way G4 reads the footer's."""
    fn = next((n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
               and n.name == "_pairs"), None)
    if fn is None:
        _record("thoughtborne.py: _pairs is gone -- the canonical hotkey order has no "
                "checked path onto the console surfaces left (D-019)")
        return
    returns = [n for n in ast.walk(fn) if isinstance(n, ast.Return)]
    node = returns[0].value if len(returns) == 1 else None
    if not (isinstance(node, ast.ListComp) and len(node.generators) == 1
            and isinstance(node.generators[0].iter, ast.Name)
            and node.generators[0].iter.id == "HOTKEYS"):
        _record(f"thoughtborne.py:{fn.lineno}: _pairs no longer reads as one "
                f"comprehension over HOTKEYS -- every console surface would follow "
                f"whatever order it hands out instead of the canonical one (D-019)")


def check_app_derives_no_key():
    """The app half of the pair contract, read as source: `thoughtborne.py`
    derives no key of its own (D-019), hands its pairs out in the canonical order
    unreordered, and takes the footer's four action names from console_ui. The
    ladder cannot import the app off Windows, so this parses it -- an AST, never a
    substring, so the same names in a comment or docstring cannot trip it."""
    tree = ast.parse(_APP.read_text(encoding="utf-8"), filename=str(_APP))
    gone = ("_key_letter", "_format_hotkey")

    for node in ast.walk(tree):
        # G1: the two letter helpers stay gone, definition and call alike.
        if isinstance(node, ast.FunctionDef) and node.name in gone:
            _record(f"thoughtborne.py:{node.lineno}: {node.name} is back -- the app "
                    f"hands full combos, the renderer decides (D-019)")
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in gone):
            _record(f"thoughtborne.py:{node.lineno}: calls {node.func.attr} -- the app "
                    f"hands full combos, the renderer decides (D-019)")
        # G2: nothing takes a combo apart at its '+'.
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in _DERIVERS and node.args
                and isinstance(node.args[0], ast.Constant) and node.args[0].value == "+"):
            _record(f"thoughtborne.py:{node.lineno}: splits a combo on '+' -- a key "
                    f"derived before the box's lead is known is the bug class #272 closed")

    # G3: every key-bearing renderer argument comes from one of the three
    # handovers, directly or through a local assigned exactly once. A name this
    # cannot resolve is skipped rather than guessed at -- G1/G2 stay the hard net.
    for fn in ast.walk(tree):
        if not isinstance(fn, ast.FunctionDef):
            continue
        assigned = {}
        for node in ast.walk(fn):
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)):
                assigned.setdefault(node.targets[0].id, []).append(node.value)
        for node in ast.walk(fn):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "console_ui"
                    and node.func.attr.startswith("render_")):
                continue
            target = getattr(u, node.func.attr, None)
            if target is None:
                _record(f"thoughtborne.py:{node.lineno}: calls console_ui."
                        f"{node.func.attr}, which the renderer does not define")
                continue
            params = list(inspect.signature(target).parameters)
            bound = {params[i]: a for i, a in enumerate(node.args) if i < len(params)}
            bound.update({kw.arg: kw.value for kw in node.keywords if kw.arg})
            for pname, arg in bound.items():
                if not (pname.endswith("_key")
                        or pname in ("keys", "stops", "footer", "lost")):
                    continue
                # G3b (#290, #295): the two panels that read their retry combo
                # out of the footer must be handed the RETRY one -- with the
                # plain footer their core sentence would name no key at all --
                # and no other surface may take it, since its prose has nothing
                # the offered retry could act on. G4 moved the order out of the
                # app; this reads the app for the one thing the move leaves it
                # responsible for, in both directions.
                if pname == "footer":
                    call = arg
                    if isinstance(arg, ast.Name):
                        values = assigned.get(arg.id, [])
                        call = values[0] if len(values) == 1 else None
                    passed = [*getattr(call, "args", []),
                              *(k.value for k in getattr(call, "keywords", [])
                                if k.arg == "retry")]
                    retry = any(isinstance(v, ast.Constant) and v.value is True
                                for v in passed)
                    if node.func.attr in _RETRY_FOOTER and not retry:
                        _record(f"thoughtborne.py:{node.lineno}: {node.func.attr} is "
                                f"not handed _footer_keys(retry=True) -- its retry "
                                f"sentence would name no key (#290)")
                    elif retry and node.func.attr not in _RETRY_FOOTER:
                        _record(f"thoughtborne.py:{node.lineno}: {node.func.attr} is "
                                f"handed _footer_keys(retry=True) -- only a panel whose "
                                f"prose reads the retry combo out of the footer may "
                                f"offer one (#295)")
                if _is_handover(arg):
                    continue
                if isinstance(arg, ast.Name):
                    values = assigned.get(arg.id, [])
                    if len(values) != 1 or _is_handover(values[0]):
                        continue
                _record(f"thoughtborne.py:{node.lineno}: {node.func.attr}'s `{pname}` "
                        f"is not one of self._show/_pairs/_footer_keys -- the app hands "
                        f"full combos and the renderer decides (D-019)")

    # G4: the #115 footer order lives in console_ui since #290, and the app reads
    # it from there rather than writing one of its own (D-019).
    _check_footer_order_from_console_ui(tree)

    # G5: the canonical order reaches the surfaces by iteration -- _pairs adds no
    # order of its own between HOTKEYS and the renderers (D-019).
    _check_pairs_iterates_hotkeys(tree)


# ---- #299 the app <-> fixture seam, measured in both directions -------------
# Which parameters the fixtures actually hand each renderer, recorded while this
# driver runs. There is no static way to know: the fixtures pass `**kwargs`
# dicts and the stress sweep builds its arguments from the tables below.
_FIXTURE_ARGS = {}
_UNWRAPPED = {}
# The actions each strip offers, as the app spells them out at its call
# sites -- against REC_ACTIONS/WAIT_ACTIONS above, which is what the ladder
# renders. Two copies of one set: exactly the shape #295 had for the footer
# before #290 moved FOOTER_ACTIONS into console_ui and left both sides reading
# the one list. A renderer taking `stops` and missing here is a hard failure.
_APP_STOPS = {"render_rec_strip": REC_ACTIONS,
              "render_waiting_strip": WAIT_ACTIONS,
              "render_insert_failed": WAIT_ACTIONS}


def _arg_shim(name, fn):
    """One recording wrapper. It delegates unchanged and keeps the wrapped
    signature (`functools.wraps`), so `fn.__name__` in the stress tables and
    every `inspect.signature` below read exactly as before. `ansi` is left out:
    both sides always pass it, and it selects styling, not content."""
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def shim(*a, **kw):
        try:
            bound = sig.bind(*a, **kw).arguments
        except TypeError:
            bound = {}          # the real call below raises on it anyway
        _FIXTURE_ARGS.setdefault(name, set()).update(
            p for p in bound if p != "ansi")
        return fn(*a, **kw)
    return shim


def _install_arg_recorder():
    """Put the shims on the module, so a fixture reaching for `u.render_x` gets
    the recording one. Must run before the first fixture renders."""
    if _UNWRAPPED:
        return              # already on -- never wrap a shim in a shim
    for name in [n for n in dir(u) if n.startswith("render_")]:
        fn = getattr(u, name)
        _UNWRAPPED[name] = fn
        setattr(u, name, _arg_shim(name, fn))


def _remove_arg_recorder():
    """Hand the module back untouched -- `python -m pytest` collects the other
    drivers in the same process (#242)."""
    for name, fn in _UNWRAPPED.items():
        setattr(u, name, fn)
    _UNWRAPPED.clear()


def _app_call_sites(tree):
    """Every `console_ui.render_*(...)` in the app as {renderer: [(node, bound)]},
    `bound` mapping parameter name to the argument's AST -- positional arguments
    resolved through the renderer's own signature, the way `_stress_kwargs` fills
    one. Today all 22 call sites are direct `console_ui.render_*` calls; a call
    behind an indirection would not be seen, which is why G1/G2 above stay the
    hard net for the key half."""
    sites = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "console_ui"
                and node.func.attr.startswith("render_")):
            continue
        target = getattr(u, node.func.attr, None)
        if target is None:
            continue        # check_app_derives_no_key records this one already
        params = list(inspect.signature(target).parameters)
        bound = {params[i]: a for i, a in enumerate(node.args) if i < len(params)}
        bound.update({kw.arg: kw.value for kw in node.keywords if kw.arg})
        sites.setdefault(node.func.attr, []).append((node, bound))
    return sites


def _check_stop_actions(name, node, arg):
    """One call site's stop actions against the set the ladder renders."""
    want = _APP_STOPS.get(name)
    if want is None:
        _record(f"thoughtborne.py:{node.lineno}: {name} is handed `stops`, but the "
                f"ladder holds no action set for it -- add one beside REC_ACTIONS/"
                f"WAIT_ACTIONS, or the strip offers stops nothing here measures")
        return
    if not (isinstance(arg, ast.Call) and getattr(arg.func, "attr", None) == "_pairs"
            and arg.args and isinstance(arg.args[0], (ast.List, ast.Tuple))):
        _record(f"thoughtborne.py:{node.lineno}: {name}'s `stops` is no longer a "
                f"literal self._pairs([...]) list -- the ladder cannot read which "
                f"actions the strip offers, so its own set stops meaning anything")
        return
    got = {e.value for e in arg.args[0].elts if isinstance(e, ast.Constant)}
    if got != want:
        _record(f"thoughtborne.py:{node.lineno}: {name} offers stops {sorted(got)}, "
                f"the ladder renders {sorted(want)} -- the strip under test is not "
                f"the one shipped (#295)")


def check_app_call_sites():
    """The seam #281 and #295 sit on: the ladder renders what the fixtures say,
    the user sees what the app passes, and until now only the key-bearing
    parameters held the two together (`check_app_derives_no_key` above, D-019).
    This compares the whole parameter set of every renderer in both directions --
    the app half read as an AST (it cannot be imported off Windows), the fixture
    half recorded during this very run -- plus the stop actions per call site.

    A parameter only the app passes leaves the ladder measuring nothing about how
    it renders; a parameter only the fixtures set means the ladder pins a surface
    the app never produces, which is what #295 was. Runs last in `main`, when
    everything above has rendered and the recording is complete.

    Of the two directions, the fixture-only one is the catch: the stress sweep hands
    every classified parameter to every renderer, so the app-only direction can fire
    only once `_stress_kwargs` has already refused the parameter -- its gain is one
    clear line beside the sweep's twenty repeats, not a detection of its own.
    """
    tree = ast.parse(_APP.read_text(encoding="utf-8"), filename=str(_APP))
    sites = _app_call_sites(tree)

    for name in sorted(set(sites) | set(_FIXTURE_ARGS)):
        if name not in sites:
            _record(f"{name} has no call site in thoughtborne.py -- the ladder "
                    f"renders a surface the app never shows")
            continue
        app = {p for _, bound in sites[name] for p in bound} - {"ansi"}
        fixture = _FIXTURE_ARGS.get(name, set())
        for p in sorted(app - fixture):
            _record(f"thoughtborne.py hands {name} a `{p}` no fixture ever sets -- "
                    f"the ladder measures nothing about how it renders")
        for p in sorted(fixture - app):
            _record(f"fixtures set {name}'s `{p}`, the app passes it at none of its "
                    f"call sites -- the ladder pins a surface the app cannot "
                    f"produce (#295)")

    for name, calls in sorted(sites.items()):
        for node, bound in calls:
            if "stops" in bound:
                _check_stop_actions(name, node, bound["stops"])

    _remove_arg_recorder()


# ---- D-019 the stress check: no framed line ever leaves 70 cells (#277) ------
_MODS = [n for n, _ in hp._CANONICAL_MODIFIERS]
_STRESS_PREFIXES = [_MODS[:i] for i in range(len(_MODS) + 1)]
# One one-cell key per action, the AltGr letters left out for the same reason
# pause and scrolllock are below: ctrl+alt+e is rejected at validation (D-030),
# so a scheme built on it would measure the guarantee against something no config
# can hold -- as would two actions sharing a key, hence one per action.
_NARROW_KEYS = [chr(ord("a") + i) for i in range(26)
                if chr(ord("a") + i) not in hp._ALTGR_DE][:len(DEFAULT_HOTKEYS)]
# As many of the display-widest static keys, derived rather than listed (#325) --
# minus pause and scrolllock, so the sweep only renders schemes a legal config can
# hold (ctrl+...+pause is rejected at validation: hp.combo_rejection_reason).
# Width is measured on the DISPLAY name, since that is what a surface renders.
_WIDE_KEYS = sorted((t for t in hp.VK_MAP if t not in hp._CTRL_SHIFTED_KEYS),
                    key=lambda t: (-len(format_combo(t)), t))[:len(DEFAULT_HOTKEYS)]


def _widest_legal_display(token):
    """The widest displayed combo a legal config can put on this key: every
    canonical modifier combo_rejection_reason allows on its own, then the key,
    in display form. Display names, not tokens (#325): 'scrolllock' is the
    longest token, but ctrl is dead on it and its display 'ScrLk' is narrower
    than 'NumDec' -- a token-derived maximum would measure the guarantee against
    something no surface ever renders. Asking per modifier understates where a
    rejection is an exact modifier match (D-030): 'v' comes back as
    Alt+Shift+Win+V though the wider Ctrl+Alt+Shift+Win+V is legal too -- never
    the other way round, and only the global maximum below is consumed."""
    mods = [m for m in _MODS
            if hp.combo_rejection_reason(hp.MODIFIER_MAP[m], token) is None]
    return format_combo(canonical_combo("+".join(mods + [token])))


# The longest combo a legal config can hold, derived from hotkey_parse rather
# than pinned: 'Ctrl+Alt+Shift+Win+NumDec', 25 cells.
MAX_COMBO = max((_widest_legal_display(t) for t in hp.VK_MAP), key=len)

_STRESS_KEY_ACTION = {"switch_key": "switch_api", "start_key": "start_recording",
                      "paste_key": "stop_recording_clipboard",
                      "retry_key": "retry_last_failed", "open_key": "open_history",
                      "settings_key": "open_settings"}
# `lost` is a pair list like the others, so the sweep renders the stolen-keys
# panel under every scheme up to MAX_COMBO -- the machine-checked width guarantee
# for its one variable-height surface. Two entries, so the plural branch is the
# one that gets stressed; the singular one is pinned by the dedicated check.
_STRESS_PAIRS = {"keys": None, "stops": REC_ACTIONS, "lost": LOST_TWO}
_STRESS_SWEEP = {"reason": (None, *u._REASON_LINES), "inconclusive": (False, True),
                 "hotkeys_ok": (False, True), "clean_exit": (False, True),
                 "sent": (False, True), "mode": (None, "typing"),
                 "paused": (False, True), "already": (False, True),
                 "wanted": (None, "Wanted Engine"),
                 # Both noapi shapes. The non-empty rung is the one a started app
                 # can still reach since #200 (an all-keys-missing start returns to
                 # the shop window), and the only one with a line for the zone.
                 "other_failures": ([],
                                    [("slot-under-test",
                                      "ConnectionError: host not found")])}
_STRESS_NEUTRAL = {
    "seq": 99999, "chars": 88888, "model_label": "Groq Whisper Large v3",
    "cap": 4000, "original_chars": 999999, "duration": 42.0,
    "when": "2026-07-11 03:14", "audio_path": PATHS[1] + r"\history\audio",
    "history_path": PATHS[2] + r"\history", "lineup": lineup_for(DEFAULT_API),
    "with_wordmark": False, "logo_lines": None, "pinned_default": None,
    "version": "v9.9.9+abcdef1",
    "provider": "Soniox",
    # #340: neutral at False, not a swept flag. `start_key` is a visible
    # parameter everywhere (below), and on the masthead the READY line is the one
    # place a shared lead leaves the full start combo standing -- a True rung
    # would replace that line and flood the visibility lane with a loss that is
    # by design. Both branches are pinned by check_shortfall_masthead instead,
    # which is the #311 assertion made by hand.
    "keys_inactive": False,
    "current_label": "Engine Under Test", "new_label": "Engine Under Test",
    "env_dir": PATHS[3],
    "action_lines": (f"check your API key in Settings ({SETTINGS}),", "then see the log"),
    # #136: the longest versions release_check lets through
    "latest": "8888.8888.8888", "installed": "9999.9999.9999-rc9999",
    "url": release_check.LATEST_URL,
}
_STRESS_OVERRIDE = {   # where one parameter name means two different things
    ("render_selftest_failed", "reason"): "self-test failed -- no transcription received",
    ("render_switch_failed", "missing"): ["SONIOX_API_KEY"],
    ("render_noapi_panel", "missing"): [("KEY_UNDER_TEST", ["engine-under-test"])],
}
# #299: which of those values must reach the screen. The tables above say what a
# parameter is worth as a width fixture; this says the surface has to show it, so
# a renderer that stops printing a value goes red instead of staying 70 cells
# wide and silent (#281). Two families are derived rather than listed, so a new
# parameter is covered the day it appears: everything filled from
# _STRESS_KEY_ACTION (a key a surface is handed is a key it shows, D-019) and
# every `*_label` (a display name by construction). What is left is per-surface,
# because the same name is not visible everywhere -- `seq` reaches the FAILED,
# INSERT and WAITING lines while the OK strip drops it in the typing branch, and
# a path or a duration is reformatted or shortened before it is shown. A visible
# value has to be DISTINCT from everything else on its surface, or the wrong one
# satisfies the check: `chars` is not `seq`, and the two engine labels are not
# names the lineup beside them already prints. Some entries need their fixture
# for that, not just their name: the noapi panel prints GROQ_API_KEY,
# SONIOX_API_KEY and ELEVENLABS_API_KEY in its own standing copy, so the env var under test is a
# synthetic one no static line can satisfy, and all three path edges shorten what
# they are given, so their fixtures have to stay inside the edge budget --
# `env_dir` sits exactly on its 55. Truncation is stressed where it is the point,
# over the four checkout depths the matrix above renders. Two absences are
# deliberate:
# `render_ok_strip`'s `seq`, which the typing branch drops, and
# `render_masthead`'s `version` (#297) -- the sweep renders the terse form
# (`with_wordmark: False`, load-bearing here, since the wordmark's plain twin
# collapses to a different line count), which has no row to carry the token.
# check_masthead_layout pins that one instead, on the column it must end on.
# Four more are deliberate and all of one shape: `render_recovered_panel`'s
# `clean_exit` and `hotkeys_ok`, `render_rec_strip`'s `paused`, and
# `render_ok_strip`'s `sent`. A flag never puts a value on a surface -- it
# picks one of two renderings, both of them true -- so an entry here could only assert that the word `False` reaches the
# screen. What a flag owes its surface is that its two branches differ at all,
# which is check_failed_reason_block's shape (`inconclusive`, asserted both
# ways). _STRESS_BRANCHING below makes that assertion for the two RECOVERED
# flags (#311) and for `paused` (#350); `sent` stays uncovered, by the decision
# recorded there.
_STRESS_VISIBLE = {
    ("render_insert_failed", "seq"), ("render_transcription_failed", "seq"),
    ("render_waiting_strip", "seq"), ("render_waiting_strip", "chars"),
    ("render_noapi_panel", "env_dir"), ("render_recovered_panel", "when"),
    ("render_selftest_failed", "reason"),
    ("render_masthead", "history_path"), ("render_recovered_panel", "audio_path"),
    ("render_noapi_panel", "missing"), ("render_noapi_panel", "other_failures"),
    ("render_switch_failed", "missing"), ("render_switch_failed", "lineup"),
    ("render_switched_panel", "lineup"), ("render_selftest_failed", "action_lines"),
    ("render_switch_failed", "wanted"),
    ("render_update_notice", "latest"), ("render_update_notice", "installed"),
    ("render_update_notice", "url"),
}
_VISIBLE_SEEN = set()      # one message per parameter, not one per sweep rung
_VISIBLE_CHECKED = set()   # every pair a sweep call actually carried


def _is_stress_visible(rname, pname):
    """Whether this renderer must show this parameter's value -- see the table."""
    return (pname in _STRESS_KEY_ACTION or pname.endswith("_label")
            or (rname, pname) in _STRESS_VISIBLE)


def _visible_tokens(value):
    """What a visible value has to put on the screen, as strings. A list or tuple
    reaches a surface as its ELEMENTS -- the lineup rows and the noapi zone are
    composed out of them and the repr appears nowhere -- so it stands for its
    elements' tokens. Three shapes yield nothing, all for the same reason: there
    is no string a screen could be asked for. A flag picks a rendering rather
    than printing itself; an empty list renders no line at all; and the empty
    string is in every text there is. A parameter that yields nothing here is one
    this table cannot speak about -- which is what the stale guard reports."""
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple)):
        return [t for item in value for t in _visible_tokens(item)]
    return [] if isinstance(value, bool) else [str(value)]


def _stress_scheme(mods, keys, mixed):
    """One rung of the combo ladder as a whole hotkey scheme: every action on the
    same modifiers with its own key (shared -- one lead for a whole box), or with
    the prefixes rotated and bare keys mixed in (no lead anywhere)."""
    scheme = {}
    for i, n in enumerate(DEFAULT_HOTKEYS):
        k = keys[i % len(keys)]
        if mixed and i % 3 == 0:
            parts = [k]                       # bare -- kills any shared lead
        elif mixed and i % 3 == 1 and mods:
            parts = mods[:1] + [k]
        else:
            parts = mods + [k]
        scheme[n] = "+".join(parts)
    return scheme


def _stress_guidance(scheme):
    """The keyless masthead's guidance line, shaped like the app's (#200): prose
    with one full combo in it, built from the scheme under test rather than typed
    out, so the longest combos reach the one framed line the app composes itself."""
    return ("To enable dictation, enter an API key in Settings "
            f"({combo_for(scheme, 'open_settings')})")


def _stress_kwargs(fn, scheme):
    """Fill one renderer's signature from the tables above, by parameter NAME: a
    `*_key` takes one full combo, `keys`/`stops`/`footer` take pair lists, and the
    sweep parameters yield one kwargs dict per branch. A parameter in none of the
    tables is a hard failure -- so a new key-bearing input cannot slip past."""
    name = fn.__name__
    base, sweep = {}, {}
    for pname in inspect.signature(fn).parameters:
        if pname == "ansi":
            continue
        if (name, pname) in _STRESS_OVERRIDE:
            base[pname] = _STRESS_OVERRIDE[(name, pname)]
        elif pname.endswith("_key") and pname in _STRESS_KEY_ACTION:
            base[pname] = combo_for(scheme, _STRESS_KEY_ACTION[pname])
        elif pname == "footer":
            base[pname] = footer_for(scheme, retry=name in _RETRY_FOOTER)
        elif pname in _STRESS_PAIRS:
            base[pname] = pairs_for(scheme, _STRESS_PAIRS[pname])
        elif pname == "lineup":
            base[pname] = lineup_for(DEFAULT_API, scheme)
        elif pname == "guidance":            # keyless masthead: with and without
            sweep[pname] = (None, _stress_guidance(scheme))
        elif pname in _STRESS_SWEEP:
            sweep[pname] = _STRESS_SWEEP[pname]
        elif pname in _STRESS_NEUTRAL:
            base[pname] = _STRESS_NEUTRAL[pname]
        else:
            _record(f"stress: {name} has an unclassified parameter {pname!r} -- put it "
                    f"in the fixture tables so a new key-bearing input cannot slip through")
            return []
    names = list(sweep)
    return [dict(base, **dict(zip(names, values)))
            for values in itertools.product(*(sweep[k] for k in names))]


def check_stress_widths():
    """Every renderer, fed schemes of growing combo length up to the canonical
    maximum (MAX_COMBO, derived above), once with one shared prefix and once with
    the prefixes mixed: no framed line may ever be anything but 70 cells, in
    either ansi state. Truncation is expected and fine -- this measures width, not
    copy. The renderer list comes from `dir(console_ui)`, so a new view is in it
    the moment it exists."""
    renderers = [getattr(u, n) for n in sorted(dir(u)) if n.startswith("render_")]
    for mods in _STRESS_PREFIXES:
        for keys in (_NARROW_KEYS, _WIDE_KEYS):
            for mixed in (False, True):
                scheme = _stress_scheme(mods, keys, mixed)
                tag = (f"{'+'.join(mods) or 'bare'}+{len(keys[0])}c/"
                       f"{'mixed' if mixed else 'shared'}")
                for fn in renderers:
                    for kw in _stress_kwargs(fn, scheme):
                        _stress_widths(f"{fn.__name__} [{tag}]", fn, kw)
    # The ladder must actually reach the longest combo a config can hold.
    top = _stress_scheme(_MODS, _WIDE_KEYS, False)
    if len(combo_for(top, "start_recording")) != len(MAX_COMBO):
        _record(f"stress: the ladder tops out below {MAX_COMBO!r} "
                f"({combo_for(top, 'start_recording')!r})")

    # The sweep above accepts truncation, so it cannot tell a guard that saves the
    # frame from one that eats a legal combo. The SAVED line is the tightest of
    # them -- its sentence plus MAX_COMBO fills the frame exactly -- so pin that it
    # still names the combination in full at the widest rebinding (#277/#280).
    saved = [strip(ln) for ln in u.render_saved_strip(42.0, MAX_COMBO, ansi=False)]
    line = next((ln for ln in saved if "next start" in ln), "")
    if MAX_COMBO not in line or "..." in line:
        _record(f"saved strip truncates the widest legal combo {MAX_COMBO!r} -- its "
                f"width guard is against copy growth, not against a rebinding: {line!r}")
    elif len(line) != u.W:
        _record(f"saved strip at {MAX_COMBO}: framed len {len(line)} != {u.W}: {line!r}")

    # The visible table stays honest: an entry the sweep never put a token on a
    # screen for checks nothing, whether the name is wrong or the fixture is.
    stale = sorted(p for p in _STRESS_VISIBLE if p not in _VISIBLE_CHECKED)
    if stale:
        _record(f"stress: no sweep call asked a screen for {stale} -- a renderer or "
                f"parameter mistyped or renamed away, or one whose every fixture "
                f"yields nothing to look for (a flag, a None, an empty list or "
                f"string): either way the entry asserts nothing")


def _stress_visibility(tag, rname, kw, lines):
    """#281's fault class as an assertion: a value classified as visible has to
    appear in the SGR-stripped rendering. The width sweep beside it cannot see
    this -- a surface that stops printing a value keeps every line at 70 cells."""
    text = None
    for pname, value in kw.items():
        if value is None or not _is_stress_visible(rname, pname):
            continue
        if (rname, pname) == ("render_transcription_failed", "settings_key") \
                and (kw["reason"] != "auth" or kw["inconclusive"]):
            continue      # the panel names this key for a rejected key only
        tokens = _visible_tokens(value)
        if pname == "lineup":       # what its two forms share: the names and the keys
            tokens = [t for label, *_, combo in value for t in (label, combo.rpartition("+")[2])]
        if not tokens:
            continue      # nothing to ask of the screen -- the stale guard has it
        _VISIBLE_CHECKED.add((rname, pname))
        if (rname, pname) in _VISIBLE_SEEN:
            continue
        if text is None:
            text = strip("\n".join(lines))
        gone = [t for t in tokens if t not in text]
        if gone:
            _VISIBLE_SEEN.add((rname, pname))
            _record(f"stress {tag}: {rname}.{pname} is classified as visible, but "
                    f"{gone[0]!r} appears nowhere in the rendering -- "
                    f"the surface went silent while every line still holds 70 "
                    f"cells (#281), or a fixture longer than what this surface "
                    f"shows of it")


def _stress_widths(name, fn, kw):
    a, pl = fn(ansi=True, **kw), fn(ansi=False, **kw)
    _stress_visibility(name, fn.__name__, kw, a)
    for i, ln in enumerate(a):
        v = strip(ln)
        if v and len(v) != u.W:
            _record(f"stress {name}[{i}]: framed len {len(v)} != {u.W}: {v!r}")
    if len(a) != len(pl):
        _record(f"stress {name}: plain line count {len(pl)} != ansi {len(a)}")
        return
    for i, (la, lp) in enumerate(zip(a, pl)):
        if len(strip(la)) != len(lp):
            _record(f"stress {name}[{i}]: twin length {len(lp)} != {len(strip(la))}")


# ---- #311 the branch check: a flag has to pick between two renderings --------
# The other half of the visible table's reasoning, for the flags it cannot speak
# for. A flag's loss is not #281's silent surface: both renderings keep their
# copy and their 70 cells, one of them just starts standing for both states --
# every clean rescue would claim a hard kill, and the panel would say "once
# hotkeys work" while they are working. The RECOVERED panel is rare and shows up
# when something already went wrong, so nobody holds it against a remembered
# baseline; that is the ladder's job. The recording strip's `paused` (#350) is in
# for what its loss would cost: a paused strip reading REC invites a dictation
# that is thrown away. `render_ok_strip`'s `sent` is left out by decision, not by
# oversight (#311): the OK strip is on screen dozens of times a
# day, so a missing `+ sent` is something a person cannot miss -- and this lane
# guards what a person cannot see.
_STRESS_BRANCHING = {
    ("render_recovered_panel", "clean_exit"),
    ("render_recovered_panel", "hotkeys_ok"),
    ("render_rec_strip", "paused"),
    ("render_switched_panel", "already"),
}


def check_stress_branches():
    """Every flag in _STRESS_BRANCHING really picks a rendering: with every other
    sweep parameter held equal, its rungs have to produce screens that differ.
    No wording is pinned -- only that something changes. Rendered on the shipped
    scheme, since this measures copy rather than width, and compared on the plain
    twin: a branch that shows only in colour leaves the ASCII screen -- the one a
    log or a plain console gets -- saying the same thing for both states."""
    for rname, pname in sorted(_STRESS_BRANCHING):
        fn = getattr(u, rname, None)
        combos = _stress_kwargs(fn, DEFAULT_HOTKEYS) if fn else []
        # Everything else the sweep varies -- what is left is constant anyway, so
        # these names alone group the rungs by "all other parameters equal".
        rest = [k for k in (combos[0] if combos else ())
                if k != pname and any(kw[k] != combos[0][k] for kw in combos)]
        groups = {}
        for kw in combos:
            groups.setdefault(tuple(repr(kw[k]) for k in rest), []).append(kw)
        if not any(len(g) > 1 for g in groups.values()):
            _record(f"branch {rname}.{pname}: the sweep never rendered two rungs of "
                    f"it -- renderer or parameter renamed away, or _STRESS_SWEEP no "
                    f"longer carries the flag: either way the entry asserts nothing")
            continue
        for g in groups.values():
            if len({"\n".join(fn(ansi=False, **kw)) for kw in g}) == len(g):
                continue
            tag = ", ".join(f"{k}={g[0][k]!r}" for k in rest)
            _record(f"branch {rname}.{pname} at [{tag}]: the rungs "
                    f"{[kw[pname] for kw in g]} render the same screen -- the flag "
                    f"no longer picks between two renderings, so one of them now "
                    f"stands for both states and the surface states the wrong "
                    f"one (#311)")


# ---- #55 override edge: no shared modifier prefix ----------------------------
def check_prefix_none_widths():
    """An override can leave the effective hotkeys without a shared modifier lead
    (a bare F-key rebind, or mixed prefixes), so the renderer derives none -- a
    framed path the shipped config never reaches. Guard the masthead KEYS grid
    and a routine strip on it at full width."""
    lineup = lineup_for(DEFAULT_API)
    # Ctrl+Shift+F12 (14 cells) is over the key-column budget and renders `[...]+F12`.
    scheme = dict(DEFAULT_HOTKEYS, start_recording="f9",
                  retry_last_failed="ctrl+shift+f12")
    fixtures = [
        ("masthead_prefix_none", u.render_masthead,
         dict(lineup=lineup, keys=pairs_for(scheme),
              history_path=PATHS[1] + r"\history",
              switch_key=combo_for(scheme, "switch_api"),
              start_key=combo_for(scheme, "start_recording"),
              with_wordmark=False)),
        ("ok_prefix_none", u.render_ok_strip,
         dict(seq=12, chars=184, sent=False, model_label="Soniox Live",
              footer=footer_for(scheme))),
    ]
    for name, fn, kw in fixtures:
        for ansi in (True, False):
            check_block(name, fn(ansi=ansi, **kw),
                        ansi=ansi)
        twin(name, fn, **kw)


# ---- #200 key-aware lineup + keyless shop-window -----------------------------
def _line_has_dim(line):
    """True if the SGR codes on this rendered line include DIM (SGR 90)."""
    codes = re.findall(r"\x1b\[([0-9;]+)m", line)
    return any("90" in c.split(";") for c in codes)


def check_keyless_lineup():
    """#200 key-aware lineup: no `(default)` tag in any no-pin rendering (#219
    reintroduced it, but only under an active pin, which none of these fixtures
    carry); a row whose key env var is absent renders DIM while keyed and current
    rows do not; the fully-keyless masthead greys every row; and its yellow
    guidance line is YELLOW, never red."""
    model = "Soniox Live"

    # `(default)` must not appear in any NO-PIN rendering (masthead/switched/
    # switch-failed), any fixture, any form -- none of these pass a pin (#219).
    fixtures = [
        ("all", lineup_for(DEFAULT_API)),
        ("keyless", lineup_keyed(None, set())),
        ("groq-only", lineup_keyed("groq-large", {"GROQ_API_KEY"})),
        ("soniox-only", lineup_keyed("soniox-live", {"SONIOX_API_KEY"})),
        ("elevenlabs-only", lineup_keyed("elevenlabs", {"ELEVENLABS_API_KEY"})),
    ]
    for fname, lu in fixtures:
        renders = [
            ("masthead", _masthead_with(lu)),
            ("switched", u.render_switched_panel(model, lu, SWITCH, ansi=True)),
            ("switch_failed", u.render_switch_failed(
                model, lu, SWITCH, SETTINGS, missing=["SONIOX_API_KEY"], ansi=True)),
        ]
        for rname, lines in renders:
            if "(default)" in strip("".join(lines)):
                _record(f"{fname}/{rname}: renders a (default) tag with no pin active")

    # Grey rule, checked positionally on the lineup renderer: zip by AVAILABLE_APIS
    # order rather than matching text, so the rule holds whatever the labels say
    # (one label may contain another, as "Soniox" was inside "Soniox Live" before
    # #342). Groq-only: the two soniox rows dim, the two groq rows not; groq-large
    # is current and must never be dim.
    present = {"GROQ_API_KEY"}
    lu = lineup_keyed("groq-large", present)
    rows = u._model_zone(lu, SWITCH, True)[1:]
    if len(rows) != len(AVAILABLE_APIS):
        _record(f"_model_zone: emitted {len(rows)} rows, "
                f"expected {len(AVAILABLE_APIS)}")
    else:
        for a, row in zip(AVAILABLE_APIS, rows):
            has_key = API_KEY_ENV[a] in present
            dim = _line_has_dim(row)
            if has_key and dim:
                _record(f"_model_zone: keyed row {a} is dim")
            if not has_key and not dim:
                _record(f"_model_zone: keyless row {a} is not dim")
            if a == "groq-large" and dim:
                _record(f"_model_zone: current row {a} must never be dim")

    # Fully-keyless masthead: every lineup row greyed + a YELLOW guidance line.
    lu = lineup_keyed(None, set())
    for a, row in zip(AVAILABLE_APIS, u._model_zone(lu, SWITCH, True)[1:]):
        if not _line_has_dim(row):
            _record(f"keyless masthead: row {a} not greyed on a fully-keyless start")
    ma = _masthead_with(lu, guidance=GUIDANCE)
    gline = next((ln for ln in ma if "enter an API key in Settings" in strip(ln)), None)
    if gline is None:
        _record("keyless masthead: yellow guidance line missing")
    else:
        codes = re.findall(r"\x1b\[([0-9;]+)m", gline)
        if not any("33" in c.split(";") for c in codes):
            _record("keyless masthead: guidance line is not YELLOW (SGR 33)")
        if any("31" in c.split(";") for c in codes):
            _record("keyless masthead: guidance line carries red (SGR 31)")
    # A keyed masthead (no guidance passed) must not sprout the line.
    keyed = _masthead_with(lineup_for(DEFAULT_API))
    if any("enter an API key in Settings" in strip(ln) for ln in keyed):
        _record("keyed masthead: guidance line shown without a keyless start")


def check_engine_keys():
    """#355, D-038: the engine list is where the engine hotkeys are learned. Bare in front
    of the names under a shared lead, with the descriptors; in full behind the names,
    without them, when there is no lead or a row would not fit. A key another program
    holds shows the placeholder, and the key of an engine without an API key is greyed
    with its row."""
    names = list(ENGINE_ACTIONS)

    def zone(scheme, lineup=None, pinned=None, ansi=True):
        lines = u._model_zone(lineup or lineup_for("soniox", scheme), SWITCH, ansi, pinned)
        check_block("engine_keys", lines, ansi=ansi)
        return [strip(ln) for ln in lines]

    shipped = dict(DEFAULT_HOTKEYS)
    for pinned in API_DISPLAY.values():         # the tag must not cost the bare form
        head, *rows = zone(shipped, pinned=pinned["label"])
        if "MODEL  Ctrl+Alt+Shift +   next: " + SWITCH not in head:
            _record(f"engine keys: the header lacks the shared lead: {head!r}")
        for digit, api, row in zip("12345", AVAILABLE_APIS, rows):
            want = f"{digit} {'>' if api == 'soniox' else ' '} {API_DISPLAY[api]['label']}"
            if not row[2:].startswith(want) or API_DISPLAY[api]["descriptor"] not in row:
                _record(f"engine keys, {pinned['label']} pinned: {row!r} lacks {want!r} "
                        "or its descriptor")

    f_keys = {n: f"ctrl+shift+f{i}" for i, n in enumerate(names, 5)}
    head, *rows = zone(dict(shipped, **f_keys), pinned=API_DISPLAY["groq"]["label"])
    if "Ctrl+Shift +" not in head or not rows[4].startswith("║F9   Groq"):
        _record(f"engine keys: two-cell keys must still fit: {head!r} {rows[4]!r}")

    full = {"one rebound": dict(shipped, select_engine_groq="f7"),
            "no modifiers": dict(shipped, **{n: f"f{i}" for i, n in enumerate(names, 5)}),
            "too wide": dict(shipped, **{n: f"ctrl+shift+{k}" for n, k in zip(
                names, ("pageup", "pagedown", "home", "end", "insert"))}),
            "widest": dict(shipped, **{n: f"ctrl+alt+shift+win+num{i}" for i, n in
                                       enumerate(names[:4])},
                           select_engine_groq="numdecimal")}
    for what, scheme in full.items():
        for ansi in (True, False):
            head, *rows = zone(scheme, pinned=API_DISPLAY["groq"]["label"], ansi=ansi)
            if "MODEL   next: " not in head:
                _record(f"engine keys, {what}: a lead over full combos: {head!r}")
            for name, row in zip(names, rows):
                if f"   {combo_for(scheme, name)} " not in row or " - " in row:
                    _record(f"engine keys, {what}: {row!r} does not show "
                            f"{combo_for(scheme, name)} in full")

    lost = [(*row[:4], u.LOST_KEY_GLYPH) if i == 1 else row
            for i, row in enumerate(lineup_for("soniox"))]
    head, *rows = zone(shipped, lost)
    if "Ctrl+Alt+Shift +" not in head or not rows[1].startswith(f"║ {u.LOST_KEY_GLYPH}   Soniox Live"):
        _record(f"engine keys: a lost key is not marked in place: {rows[1]!r}")

    grey = u._model_zone(lineup_keyed("groq", {"GROQ_API_KEY"}), SWITCH, True)[1]
    if "\x1b[1m" in grey or f"\x1b[{u.DIM}m1\x1b" not in grey:
        _record(f"engine keys: the key of an unusable engine is not greyed: {grey!r}")

    texts = {what: strip("\n".join(u.render_switch_failed(
        "Soniox v6", lineup_for("soniox"), SWITCH, SETTINGS, missing, wanted="Soniox Live v6",
        ansi=True))) for what, missing in (("key", ["SONIOX_API_KEY"]), ("other", []))}
    for what, wanted in (("key", "missing: SONIOX_API_KEY"), ("key", f"Settings ({SETTINGS})"),
                         ("other", "see thoughtborne.log"), ("key", "Soniox Live v6 is not available"),
                         ("other", "staying on Soniox v6")):
        if wanted not in texts[what]:
            _record(f"engine keys: the FAILED panel ({what}) does not say {wanted!r}")
    if "Settings" in texts["other"]:
        _record("engine keys: the FAILED panel asks for a key that is not missing")


def _masthead_with(lineup, *, guidance=None, pinned_default=None,
                   keys=None, keys_inactive=False, ansi=True):
    """A masthead render for the #200/#219/#340 checks, wordmark on, given lineup.
    `keys` defaults to the shipped pairs; a shortfall fixture hands in the same
    list with the stolen combos replaced (pairs_lost)."""
    return u.render_masthead(
        lineup, PAIRS if keys is None else keys, PATHS[1] + r"\history", SWITCH,
        START, guidance=guidance, with_wordmark=True, logo_lines=u.ACTIVE_LOGO_MARK,
        pinned_default=pinned_default, keys_inactive=keys_inactive, ansi=ansi)


def check_pinned_default_tag():
    """#219: a valid fixed-mode pin tags its engine's masthead row with a dim
    ` (default)` -- only that row, dim even when the row is bold (current), gone
    when the row is keyless (#200 wins), and only in the masthead (switched /
    switch-failed never receive a pin, covered by check_keyless_lineup's ban);
    and with any engine pinned, the masthead frame still holds (#342)."""
    TAG = " (default)"
    DIM_TAG = f"\x1b[{u.DIM}m{TAG}\x1b[0m"        # exact bytes of (" (default)", (DIM,))

    # The label match relies on label uniqueness -- assert it (cheap insurance;
    # a future duplicate label would tag two rows).
    labels = [API_DISPLAY[a]["label"] for a in AVAILABLE_APIS]
    if len(set(labels)) != len(labels):
        _record("API_DISPLAY labels are not unique; pinned_default match is ambiguous")

    # (A) pin on a NON-current keyed engine: tag present, dim, exactly one row.
    lu = lineup_for("soniox-live")               # all keyed; current = soniox-live
    pin = API_DISPLAY["groq"]["label"]           # pin a different engine
    ma = _masthead_with(lu, pinned_default=pin)
    check_block("masthead/pinned", ma, ansi=True)
    tag_rows = [ln for ln in ma if TAG in strip(ln)]
    if len(tag_rows) != 1:
        _record(f"pinned masthead: {len(tag_rows)} rows carry the tag, expected 1")
    else:
        row = tag_rows[0]
        if pin not in strip(row):
            _record("pinned masthead: tag is not on the pinned engine's row")
        if DIM_TAG not in row:
            _record("pinned masthead: (default) tag is not dim (SGR 90)")

    # (B) pin on the CURRENT (bold) engine: the bold row still carries a dim tag.
    lu = lineup_for("groq")
    ma = _masthead_with(lu, pinned_default=API_DISPLAY["groq"]["label"])
    brow = next((ln for ln in ma
                 if API_DISPLAY["groq"]["label"] in strip(ln) and TAG in strip(ln)), None)
    if brow is None or DIM_TAG not in brow or f"\x1b[{u.BOLD}m" not in brow:
        _record("pinned+current masthead: expected a bold row with a dim (default) tag")

    # (C) keyless pin: the #200 keyless dim wins -> NO tag anywhere.
    lu = lineup_keyed("groq-large", {"GROQ_API_KEY"})   # the two soniox rows keyless
    ma = _masthead_with(lu, pinned_default=API_DISPLAY["soniox-live"]["label"])
    if TAG in strip("".join(ma)):
        _record("keyless pinned masthead: a greyed row still shows (default)")

    # (D) plain twin: ASCII tag present on the pinned row, no ESC.
    lu = lineup_for("soniox-live")
    mplain = u.render_masthead(
        lu, PAIRS, PATHS[1] + r"\history", SWITCH,
        START, with_wordmark=True, logo_lines=u.ACTIVE_LOGO_MARK,
        pinned_default=API_DISPLAY["groq"]["label"], ansi=False)
    prow = next((ln for ln in mplain if API_DISPLAY["groq"]["label"] in ln), None)
    if prow is None or TAG not in prow or "\x1b" in prow:
        _record("pinned masthead plain twin: ASCII (default) tag missing or ESC present")

    # (E) every engine pinned once, both forms: the tag lengthens that one row, and
    # nothing wraps or truncates it, so the frame holds only while the pinned row's
    # descriptor fits beside the longest label (#342).
    for a in AVAILABLE_APIS:
        for ansi in (True, False):
            check_block(f"masthead/pinned-{a}{'' if ansi else '/plain'}",
                        _masthead_with(lineup_for(DEFAULT_API), ansi=ansi,
                                       pinned_default=API_DISPLAY[a]["label"]),
                        ansi=ansi)


def check_engine_has_key():
    """#200 pure predicate: presence-only, blank == absent, right var per engine,
    and the map covering exactly AVAILABLE_APIS (a new engine without a key
    mapping would otherwise render its row dim forever)."""
    cases = [
        (engine_has_key("groq", {"GROQ_API_KEY": "x"}), True, "present key"),
        (engine_has_key("groq", {"GROQ_API_KEY": "  "}), False, "blank key == absent"),
        (engine_has_key("groq", {}), False, "missing key"),
        (engine_has_key("soniox-live", {"GROQ_API_KEY": "x"}), False, "wrong var (groq for soniox-live)"),
        (engine_has_key("soniox", {"SONIOX_API_KEY": "x"}), True, "soniox off SONIOX_API_KEY"),
        (engine_has_key("elevenlabs", {"ELEVENLABS_API_KEY": "x"}), True,
         "elevenlabs off ELEVENLABS_API_KEY"),
        (engine_has_key("elevenlabs", {"SONIOX_API_KEY": "x"}), False,
         "wrong var (soniox for elevenlabs)"),
        (engine_has_key("nope", {}), False, "unknown engine"),
    ]
    for got, want, label in cases:
        if got is not want:
            _record(f"engine_has_key ({label}): got {got!r}, expected {want!r}")
    if set(API_KEY_ENV) != set(AVAILABLE_APIS):
        _record(f"API_KEY_ENV covers {set(API_KEY_ENV)} != AVAILABLE_APIS {set(AVAILABLE_APIS)}")


def _fail_report():
    """The failure half of main's report -- also the early exit below (#290)."""
    print(f"FAIL: {len(failures)} violation(s)")
    for f in failures[:60]:
        print("  " + f)
    return 1


# ---- the parameter matrix ----------------------------------------------------
def main():
    # The static key tables speak before anything renders, and stop the run when
    # they are broken (#290). A footer action without a KEY_WORDS entry is a
    # KeyError inside the very first footer below, so a guard that only recorded
    # -- or ran later -- would be decoration: the traceback would end the run
    # before its message was ever printed. Everything this pass reads is a table
    # the renderings below consume, so there is nothing left to measure anyway.
    check_key_tables_and_budgets()
    if failures:
        return _fail_report()

    # From here on every render call is recorded, parameter names only:
    # check_app_call_sites at the end compares that against the app's own call
    # sites (#299). It goes on before the first fixture and comes off in that
    # check -- nothing renders afterwards.
    _install_arg_recorder()

    for api in AVAILABLE_APIS:
        model = API_DISPLAY[api]["label"]
        lineup = lineup_for(api)

        for path in PATHS:
            run("masthead", u.render_masthead, dict(
                lineup=lineup, keys=PAIRS, history_path=path + r"\history",
                switch_key=SWITCH, start_key=START, version=VER_RELEASE,
                with_wordmark=True))
        # masthead with the active a5 mark beside the wordmark (as the app wires it)
        run("masthead_logo", u.render_masthead, dict(
            lineup=lineup, keys=PAIRS, history_path=PATHS[1] + r"\history",
            switch_key=SWITCH, start_key=START, version=VER_CHECKOUT,
            logo_lines=u.ACTIVE_LOGO_MARK, with_wordmark=True))
        # #297 the version token at its edges: the dev form a #306 test build
        # carries (rendered here so the charset and width lanes see the string an
        # installed dev copy actually shows; its geometry is asserted by name in
        # check_masthead_layout), the longest that still fits, one column past it
        # (dropped whole), one carrying a character outside the class -- which the
        # charset lanes above catch the moment it is rendered rather than dropped
        # -- and a broken install with none at all.
        for label, ver in (("dev", VER_DEV), ("max", VER_MAX), ("over", VER_OVER),
                           ("junk", VER_JUNK), ("none", None)):
            run(f"masthead_version/{label}", u.render_masthead, dict(
                lineup=lineup, keys=PAIRS, history_path=PATHS[1] + r"\history",
                switch_key=SWITCH, start_key=START, version=ver,
                logo_lines=u.ACTIVE_LOGO_MARK, with_wordmark=True))
        run("ready", u.render_masthead, dict(
            lineup=lineup, keys=PAIRS, history_path=PATHS[1] + r"\history",
            switch_key=SWITCH, start_key=START, with_wordmark=False))

        run("rec", u.render_rec_strip, dict(stops=REC_STOPS))
        run("rec/paused", u.render_rec_strip, dict(stops=REC_STOPS, paused=True))
        run("cancelled", u.render_cancelled_strip, {})
        run("saved", u.render_saved_strip, dict(duration=12.3, retry_key=RETRY))
        run("hotkeys_failed", u.render_hotkeys_failed, {})
        run("switched", u.render_switched_panel,
            dict(new_label=model, lineup=lineup, switch_key=SWITCH))
        run("switch_failed", u.render_switch_failed,
            dict(current_label=model, lineup=lineup, switch_key=SWITCH, settings_key=SETTINGS,
                 missing=["SONIOX_API_KEY", "GROQ_API_KEY"]))
        run("switch_failed", u.render_switch_failed,   # empty branch (non-key skips)
            dict(current_label=model, lineup=lineup, switch_key=SWITCH, settings_key=SETTINGS, missing=[]))
        # #355: an engine's own hotkey -- it was active already, or cannot be selected
        run("switched", u.render_switched_panel,
            dict(new_label=model, lineup=lineup, switch_key=SWITCH, already=True))
        for missing in (["ELEVENLABS_API_KEY"], []):
            run("switch_failed", u.render_switch_failed,
                dict(current_label=model, lineup=lineup, switch_key=SWITCH,
                     settings_key=SETTINGS, missing=missing, wanted=model))
        run("device_loss", u.render_device_loss,
            dict(duration=12.0, model_label=model, footer=FFOOTER))
        run("mic_failed", u.render_mic_failed,   # #179: audio stream would not open
            dict(model_label=model, footer=FOOTER))
        run("selftest_failed", u.render_selftest_failed, dict(   # mirrors the app copy (thoughtborne.py)
            reason="self-test failed -- no transcription received",
            action_lines=(f"check your API key in Settings ({SETTINGS}),", f"then see {LOG_FILE.name} for details")))

        for seq in (None, 12, 99999):
            for chars in (7, 184, 99999):
                for sent in (False, True):
                    run("ok", u.render_ok_strip, dict(
                        seq=seq, chars=chars, sent=sent, model_label=model, footer=FOOTER))
                run("waiting", u.render_waiting_strip, dict(
                    seq=seq, chars=chars, stops=WAIT_STOPS))

        # #7 typed insert: the cap annotation beside the char count (mode='typing',
        # chars <= cap), and the yellow CAPPED strip for a truncated one.
        for chars in (7, 184, 4000):
            for sent in (False, True):
                run("ok/typing", u.render_ok_strip, dict(
                    seq=12, chars=chars, sent=sent, model_label=model,
                    footer=FOOTER, mode="typing", cap=4000))
        for original_chars in (4001, 30818, 999999):
            run("typed_capped", u.render_typed_capped, dict(
                cap=4000, original_chars=original_chars, paste_key=PASTE,
                model_label=model, footer=FOOTER))

        for seq in (None, 12, 99999):
            # #159: one FAILED render per reason (incl. the None catch-all that omits
            # the block) x every provider token, in both ansi states.
            for reason in (None, "no-connection", "service-error", "rate-limited", "auth", "no-credit"):
                for provider in ("Soniox", "Groq", "ElevenLabs"):
                    run("transcription_failed", u.render_transcription_failed, dict(
                        seq=seq, model_label=model, footer=FFOOTER,
                        settings_key=SETTINGS, reason=reason, provider=provider))
            # inconclusive (Soniox-Live async file lane empty + errored): the flag wins
            # over the category, so the "came back empty" message shows.
            run("transcription_failed", u.render_transcription_failed, dict(
                seq=seq, model_label=model, footer=FFOOTER, settings_key=SETTINGS,
                reason="service-error", provider="Soniox", inconclusive=True))
            run("insert_failed", u.render_insert_failed, dict(
                seq=seq, stops=WAIT_STOPS, model_label=model, footer=FOOTER))

        for clean in (True, False):
            for hk in (True, False):
                run("recovered", u.render_recovered_panel, dict(
                    when="2026-07-11 03:14", duration=42, clean_exit=clean,
                    hotkeys_ok=hk, audio_path=PATHS[3] + r"\history\audio", retry_key=RETRY))

    # #200 keyless shop-window (api-independent): the masthead with every lineup
    # row greyed + a yellow guidance line, and the calm keyless notice a hotkey
    # press raises. run() sweeps both ansi states; check_block enforces width,
    # charset, the plain twin, and (both being yellow) red-exclusivity.
    run("masthead_keyless", u.render_masthead, dict(
        lineup=lineup_keyed(None, set()), keys=PAIRS,
        history_path=PATHS[1] + r"\history",
        switch_key=SWITCH, start_key=START, guidance=GUIDANCE, with_wordmark=True))
    run("keyless", u.render_keyless_notice, dict(settings_key="Ctrl+Alt+G"))
    twin("keyless", u.render_keyless_notice, settings_key="Ctrl+Alt+G")

    # No speech found (#133): a benign yellow verdict, no api-dependent fixture.
    # #159 adds the mic hint + the open-history pointer (the panel's sole Ctrl+Alt).
    run("no_speech", u.render_no_speech, dict(open_key=OPEN))

    # Single-instance guard + honest hotkey verdict (#166/#340), both
    # api-independent: the calm ALREADY RUNNING notice (CYAN, never red) and the
    # stolen-keys advisory in both its forms (YELLOW, never red -- most keys
    # still work). run() sweeps both ansi states and check_block enforces "not
    # red" on all of them.
    run("already_running", u.render_already_running, {})
    # #136: news, not a fault -- so never red either.
    run("update_notice", u.render_update_notice, UPDATE)
    run("hotkeys_stolen", u.render_hotkeys_stolen, dict(lost=STOLEN_ONE))
    run("hotkeys_stolen", u.render_hotkeys_stolen, dict(lost=STOLEN_TWO))
    # #340: the masthead a shortfall shows -- the verdict in place of READY, the
    # placeholder in the grid, in both ansi states.
    run("masthead_shortfall", u.render_masthead, dict(
        lineup=lineup_for(DEFAULT_API), keys=pairs_lost(PAIRS, LOST_TWO),
        history_path=PATHS[1] + r"\history", switch_key=SWITCH, start_key=START,
        keys_inactive=True, with_wordmark=True))

    # No-API: MISSING (keys only) and PROBLEMS (with a non-key failure)
    run("noapi", u.render_noapi_panel, dict(
        missing=[("ELEVENLABS_API_KEY", ["elevenlabs"]),
                 ("SONIOX_API_KEY", ["soniox-live", "soniox"]),
                 ("GROQ_API_KEY", ["groq-large", "groq"])],
        other_failures=[], env_dir=PATHS[1]))
    run("noapi", u.render_noapi_panel, dict(
        missing=[("SONIOX_API_KEY", ["soniox-live", "soniox"])],
        other_failures=[("groq", "ConnectionError: [Errno 11001] getaddrinfo failed for api.groq.com")],
        env_dir=PATHS[3]))

    # ---- structural twin checks (skip the wordmark masthead) -----------------
    lineup = lineup_for(DEFAULT_API)
    twin("ready", u.render_masthead, lineup=lineup, keys=PAIRS,
         history_path=PATHS[1] + r"\history", switch_key=SWITCH,
         start_key=START, with_wordmark=False)
    twin("rec", u.render_rec_strip, stops=REC_STOPS)
    twin("rec/paused", u.render_rec_strip, stops=REC_STOPS, paused=True)
    twin("waiting", u.render_waiting_strip, seq=12, chars=184, stops=WAIT_STOPS)
    twin("ok", u.render_ok_strip, seq=12, chars=184, sent=False,
         model_label="Groq Whisper Large v3", footer=FOOTER)
    twin("ok/typing", u.render_ok_strip, seq=12, chars=184, sent=True,
         model_label="Soniox Live", footer=FOOTER,
         mode="typing", cap=4000)
    twin("typed_capped", u.render_typed_capped, cap=4000, original_chars=30818,
         paste_key=PASTE, model_label="Soniox Live", footer=FOOTER)
    twin("transcription_failed", u.render_transcription_failed, seq=12,
         model_label="Soniox Live", footer=FFOOTER, settings_key=SETTINGS)
    twin("transcription_failed/reason", u.render_transcription_failed, seq=12,
         model_label="Soniox Live", footer=FFOOTER, settings_key=SETTINGS,
         reason="no-connection", provider="Soniox")
    twin("transcription_failed/credits", u.render_transcription_failed, seq=12,
         model_label="Soniox Live", footer=FFOOTER, settings_key=SETTINGS,
         reason="no-credit", provider="Soniox")
    twin("mic_failed", u.render_mic_failed, model_label="Soniox Live",
         footer=FOOTER)
    twin("recovered", u.render_recovered_panel, when="2026-07-11 03:14", duration=42,
         clean_exit=False, hotkeys_ok=False, audio_path=PATHS[3] + r"\history\audio", retry_key=RETRY)
    twin("no_speech", u.render_no_speech, open_key=OPEN)
    twin("already_running", u.render_already_running)
    twin("update_notice", u.render_update_notice, **UPDATE)
    twin("hotkeys_stolen/one", u.render_hotkeys_stolen, lost=STOLEN_ONE)
    twin("hotkeys_stolen/two", u.render_hotkeys_stolen, lost=STOLEN_TWO)
    # The placeholder's plain twin is the point here: one ASCII cell, so the grid
    # stays column-aligned on a console that gets no Unicode (#340).
    twin("ready_shortfall", u.render_masthead, lineup=lineup,
         keys=pairs_lost(PAIRS, LOST_TWO),
         history_path=PATHS[1] + r"\history", switch_key=SWITCH, start_key=START,
         keys_inactive=True, with_wordmark=False)
    twin("noapi", u.render_noapi_panel, missing=[("SONIOX_API_KEY", ["soniox-live", "soniox"])],
         other_failures=[], env_dir=PATHS[1])

    # ---- grid + seq column anchors (default config) --------------------------
    # D-019 reading order, pinned at the anchors: rows of three, the last one
    # holding what is left over. The rows together pin the sequence, the row count
    # and that no action is missing; a short row leaves its unused anchors empty.
    grid = u._keys_grid_lines(PAIRS, KEY_PREFIX, True)
    order, anchors = ("WAD", "YHX", "PRL", "6GT", "4"), (2, 24, 46)
    if len(grid) != len(order):
        _record(f"KEYS grid: expected {len(order)} rows, got {len(grid)}")
    for i, (row, want) in enumerate(zip(grid, order)):
        content = strip(row)[1:-1]       # drop the ║ borders -> cells at cols 2/24/46
        cols = tuple(c - 1 for c in _cell_columns(row))      # same: border off
        if cols != anchors[:len(want)]:
            _record(f"KEYS grid row {i}: cells at {cols}, expected "
                    f"{anchors[:len(want)]}: {content!r}")
        got = "".join(content[c] for c in anchors).rstrip()
        if got != want:
            _record(f"KEYS grid row {i} reads {got!r}, expected {want!r}: {content!r}")
    # quit closes the grid (D-019: the rare things last, quit after all of them) --
    # the very last cell, wherever the action count puts it.
    last = strip(grid[-1])[1:-1]
    if not last.rstrip().endswith("  4  quit"):
        _record(f"KEYS grid: '4 quit' does not close the grid: {last!r}")
    ok = u.render_ok_strip(12, 184, False, "Soniox Live", FOOTER,
                           ansi=True)
    row1 = strip(ok[2])   # top border, +1 headroom line, then the OK row (#109 fold-in)
    if not row1[u.SEQCOL:].lstrip().startswith("seq 12"):
        _record(f"OK strip seq anchor {u.SEQCOL} broken: {row1!r}")

    # ---- #109 logo fold-in state --------------------------------------------
    check_logo_state()

    # ---- #115 cockpit polish: accent, masthead layout, once-per-box ---------
    check_accent_state()
    check_masthead_layout()
    check_ctrl_alt_counts()

    # ---- #340 partial hotkey loss: verdict, placeholder, stolen-keys panel --
    check_shortfall_masthead()
    check_hotkeys_stolen_panel()
    check_glyph_on_strips()

    check_failed_reason_block()
    check_no_speech_open_key_width()
    check_strip_structure()
    check_typed_cap_surfaces()

    # ---- D-019 pair contract: the schemes and the two strips ----------------
    # (the key tables and cell geometry ran first, above)
    check_grid_schemes()
    check_strip_pairs()
    check_paused_strip()

    # ---- D-019 the footers and panels, the app half, the width stress (#277) -
    check_footer_schemes()
    check_footer_lead_fallback()
    check_app_derives_no_key()
    check_stress_widths()
    check_stress_branches()

    # ---- #55 override edge: a scheme with no shared lead ---------------------
    check_prefix_none_widths()

    # ---- #200 key-aware lineup + keyless shop-window -------------------------
    check_keyless_lineup()
    check_engine_keys()
    check_engine_has_key()

    # ---- #219 dim (default) tag on the fixed-pin engine ----------------------
    check_pinned_default_tag()

    # ---- #299 the app <-> fixture seam, both ways ---------------------------
    # Last, so the recording above covers every fixture and the stress sweep.
    check_app_call_sites()

    # ---- report -------------------------------------------------------------
    if SHOW:
        for name, lines in shown:
            print(f"----- {name} -----")
            for ln in lines:
                print(strip(ln))
            print()

    if failures:
        return _fail_report()
    print("OK: all console_ui screens pass width/charset/twin/anchor checks")
    return 0


def test_all():
    """The pytest entry point (#242): the whole driver as one collected test. The
    recorder comes off on every path -- a red run returns before the check that
    normally removes it, and the other drivers share this process."""
    try:
        assert main() == 0
    finally:
        _remove_arg_recorder()


if __name__ == "__main__":
    sys.exit(main())
