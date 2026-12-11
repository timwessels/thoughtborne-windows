#!/usr/bin/env python3
"""Guard that every SVG form of the console's pixel logo is the console's art.

The console masthead is half-block text (`console_ui.LOGO_MARK_A5` beside
`console_ui.WM`). Outside a terminal the same art is drawn as SVG geometry,
written by `assets/logo/make_pixel_svg.py`: the README header lockup (light and
dark), the site hero in both landing pages, and the site favicon. Nothing reruns
that script on its own, and path data cannot be checked by eye, so a change to
the mark, the wordmark or the accent would leave those files silently stale.
This driver reads each file back into a pixel grid and holds it to the console:

  - the reference is what the console prints: the real `_masthead_wordmark` rows
    with the colour codes and the frame taken off, decoded here and not by the
    generator, so the generator's own reading of the art is under test too;
  - each lockup (README light and dark, hero DE and EN) paints exactly those
    pixels, the mark's in one colour and the wordmark's in another, and nothing
    else. An element or attribute this driver cannot read is a failure, never a
    skip;
  - colours: the dark lockup's mark and the stylesheet's `--accent`, which the
    hero's mark takes, are `console_ui.ACCENT`; the other colours are fixed
    below, as `assets/logo/README.md` lists them;
  - the favicon paints the mark alone, centred in its 8x8 box;
  - the files on disk are what the generator writes, to the byte apart from the
    line endings a Windows checkout may convert, so a hand edit shows and the
    generator cannot rot unnoticed;
  - no site page draws with block or box-drawing glyphs. The hero was live text
    in a monospace face once and broke on phones: their monospace face lacks
    those glyphs, the fallback font's advance differs from the width of the
    spaces, and the rows stop lining up. Geometry has no such dependency.

    python3 test_pixel_svg.py           # verify, exit non-zero on failure
    python3 test_pixel_svg.py --show    # also print each decoded grid

Pure stdlib, Python 3.11+, off-Windows. Not covered: the favicon's two raster
siblings (`docs/favicon.ico`, `docs/apple-touch-icon.png`). Sibling of
test_app_icon.py: a CASES list, PASS/FAIL print, non-zero exit.
"""
import importlib.util
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
import console_ui  # noqa: E402

SHOW = "--show" in sys.argv
LOGO = REPO / "assets" / "logo"
DOCS = REPO / "docs"
GENERATOR = LOGO / "make_pixel_svg.py"
LOCKUP_LIGHT = LOGO / "thoughtborne-pixel-lockup.svg"
LOCKUP_DARK = LOGO / "thoughtborne-pixel-lockup-dark.svg"
FAVICON = DOCS / "favicon.svg"
PAGES = (DOCS / "index.html", DOCS / "en" / "index.html")
STYLE = DOCS / "style.css"

PX_W, PX_H = 6, 5            # one half-block pixel in the lockups' SVG units
FAVICON_BOX = 8
NAVY, ACCENT_DEEP, OFF_WHITE = "#0E202E", "#0F6BA8", "#DEE7ED"   # assets/logo/README.md

SVG_NS = "{http://www.w3.org/2000/svg}"
SGR = re.compile(r"\x1b\[[0-9;]*m")
HERO = re.compile(r'<svg class="term-logo".*?</svg>', re.S)
RUN = r"M(\d+) (\d+)h(\d+)v(\d+)h-(\d+)z"   # one closed box of the hero's path data


def read(path):
    """A file's text with LF line endings, whatever the checkout made of them."""
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def rel(path):
    return path.relative_to(REPO).as_posix()


# ======================================================================
# the reference: the art as the console prints it
# ======================================================================
def console_rows():
    """The masthead's art rows as printed, with colour codes, frame and indent off."""
    printed = console_ui._masthead_wordmark(console_ui.ACTIVE_LOGO_MARK, "", True)
    art = [SGR.sub("", r).strip("║") for r in printed if any(ch in r for ch in "▀▄█")]
    assert art, "the console masthead printed no half-block rows"
    for r in art:
        assert set(r) <= set(" ▀▄█"), f"unexpected glyphs in a masthead art row: {r!r}"
    indent = min(len(r) - len(r.lstrip(" ")) for r in art)
    return [r[indent:].rstrip(" ") for r in art]


def decode(rows):
    """Half-block rows as pixel rows, two per text row (True = ink)."""
    width = max(len(r) for r in rows)
    grid = []
    for row in rows:
        row = row.ljust(width)
        grid.append([ch in "▀█" for ch in row])
        grid.append([ch in "▄█" for ch in row])
    return grid


def ink(grid):
    return {(x, y) for y, row in enumerate(grid) for x, on in enumerate(row) if on}


def accent_hex():
    m = re.fullmatch(r"38;2;(\d+);(\d+);(\d+)", console_ui.ACCENT)
    assert m, f"console_ui.ACCENT is not a 24-bit colour: {console_ui.ACCENT!r}"
    return "#%02X%02X%02X" % tuple(int(v) for v in m.groups())


def ascii_art(pixels, cols, rows):
    return "\n".join("".join("#" if (x, y) in pixels else "." for x in range(cols))
                     for y in range(rows))


# ======================================================================
# reading the files back
# ======================================================================
def grid_size(root, unit_w, unit_h, where):
    box = root.attrib.get("viewBox", "").split()
    assert len(box) == 4 and box[:2] == ["0", "0"], f"{where}: unexpected viewBox {box}"
    w, h = int(box[2]), int(box[3])
    assert w % unit_w == 0 and h % unit_h == 0, f"{where}: viewBox {w}x{h} is off the pixel grid"
    return w // unit_w, h // unit_h


def paint(pixels, x, y, w, h, where):
    """Add one box to a pixel set; it must sit on the pixel grid and paint nothing twice."""
    assert w > 0 and h > 0, f"{where}: an empty box at {x},{y}"
    assert x % PX_W == 0 and w % PX_W == 0 and y % PX_H == 0 and h % PX_H == 0, \
        f"{where}: the box {w}x{h} at {x},{y} is off the pixel grid"
    for py in range(y // PX_H, (y + h) // PX_H):
        for px in range(x // PX_W, (x + w) // PX_W):
            assert (px, py) not in pixels, f"{where}: pixel ({px},{py}) is painted twice"
            pixels.add((px, py))


def lockup_file(path):
    """A standalone lockup as ({fill: pixels}, cols, rows); anything but plain rects fails."""
    where = rel(path)
    root = ET.fromstring(read(path))
    assert root.tag == SVG_NS + "svg", f"{where}: the root element is {root.tag}"
    assert set(root.attrib) <= {"viewBox", "width", "height", "shape-rendering", "role",
                                "aria-label"}, f"{where}: unread root attributes {sorted(root.attrib)}"
    cols, rows = grid_size(root, PX_W, PX_H, where)
    painted = {}
    for el in root:
        assert el.tag == SVG_NS + "rect" and set(el.attrib) == {"x", "y", "width", "height", "fill"}, \
            f"{where}: an element this driver cannot read: {el.tag} {sorted(el.attrib)}"
        a = el.attrib
        paint(painted.setdefault(a["fill"], set()),
              int(a["x"]), int(a["y"]), int(a["width"]), int(a["height"]), where)
    return painted, cols, rows


def hero_markup(page):
    found = HERO.findall(read(page))
    assert len(found) == 1, f'{rel(page)}: expected one <svg class="term-logo">, found {len(found)}'
    return found[0]


def hero(page):
    """A page's hero as ({class: pixels}, cols, rows); anything but closed boxes fails."""
    where = rel(page)
    root = ET.fromstring(hero_markup(page))
    assert set(root.attrib) <= {"class", "viewBox", "width", "height", "shape-rendering",
                                "aria-hidden"}, f"{where}: unread root attributes {sorted(root.attrib)}"
    cols, rows = grid_size(root, PX_W, PX_H, where)
    painted = {}
    for el in root:
        assert el.tag == "path" and set(el.attrib) == {"class", "d"}, \
            f"{where}: an element this driver cannot read: {el.tag} {sorted(el.attrib)}"
        d = el.attrib["d"]
        assert re.fullmatch(f"(?:{RUN})+", d), f"{where}: path data beyond closed boxes"
        pixels = painted.setdefault(el.attrib["class"], set())
        for x, y, w, h, back in re.findall(RUN, d):
            assert back == w, f"{where}: a box at {x},{y} does not close on itself"
            paint(pixels, int(x), int(y), int(w), int(h), where)
    return painted, cols, rows


def check_lockup(painted, cols, rows, mark_key, word_key, where):
    """The painted pixels are the printed masthead: mark and wordmark, each in its own key."""
    grid = decode(console_rows())
    assert (cols, rows) == (len(grid[0]), len(grid)), \
        f"{where}: {cols}x{rows} pixels, the console prints {len(grid[0])}x{len(grid)}"
    mark_w = max(len(r) for r in console_ui.ACTIVE_LOGO_MARK)
    want = {mark_key: {p for p in ink(grid) if p[0] < mark_w},
            word_key: {p for p in ink(grid) if p[0] >= mark_w}}
    assert set(painted) == set(want), \
        f"{where}: paints in {sorted(painted)}, expected {sorted(want)}"
    for key, pixels in want.items():
        missing, extra = pixels - painted[key], painted[key] - pixels
        assert not missing and not extra, (
            f"{where}: {key} is not the console's art "
            f"({len(missing)} pixel(s) missing, {len(extra)} too many); "
            f"rerun {rel(GENERATOR)}")
    if SHOW:
        print(f"--- {where}")
        print(ascii_art(painted[mark_key] | painted[word_key], cols, rows))


# ======================================================================
# cases
# ======================================================================
def test_readme_lockups_are_the_console_masthead():
    for path, mark_fill, word_fill in ((LOCKUP_LIGHT, ACCENT_DEEP, NAVY),
                                       (LOCKUP_DARK, accent_hex(), OFF_WHITE)):
        painted, cols, rows = lockup_file(path)
        check_lockup(painted, cols, rows, mark_fill, word_fill, rel(path))


def test_site_hero_is_the_console_masthead():
    for page in PAGES:
        painted, cols, rows = hero(page)
        check_lockup(painted, cols, rows, "lg-mark", "lg-word", rel(page))
    assert hero_markup(PAGES[0]) == hero_markup(PAGES[1]), \
        "the two landing pages carry different hero markup"


def test_site_hero_takes_the_console_colours():
    css = read(STYLE)
    for cls, var in (("lg-mark", "--accent"), ("lg-word", "--term-text")):
        assert re.search(rf"\.{cls}\s*\{{\s*fill:\s*var\({var}\);\s*\}}", css), \
            f"style.css no longer fills .{cls} with var({var})"
    for var, colour in (("--accent", accent_hex()), ("--term-text", OFF_WHITE)):
        found = re.findall(rf"{var}:\s*(#[0-9A-Fa-f]{{6}})\b", css)
        assert found and all(c.upper() == colour for c in found), \
            f"style.css sets {var} to {found}, the console colour is {colour}"


def test_favicon_is_the_mark():
    where = rel(FAVICON)
    text = read(FAVICON)
    root = ET.fromstring(text)
    assert root.tag == SVG_NS + "svg" and set(root.attrib) <= {"viewBox", "shape-rendering"}, \
        f"{where}: unread root {root.tag} {sorted(root.attrib)}"
    assert grid_size(root, 1, 1, where) == (FAVICON_BOX, FAVICON_BOX), f"{where}: not an 8x8 box"
    grid = decode(console_ui.LOGO_MARK_A5)
    ox, oy = (FAVICON_BOX - len(grid[0])) / 2, (FAVICON_BOX - len(grid)) / 2
    pixels = set()
    for el in root:
        if el.tag == SVG_NS + "style":
            continue
        assert el.tag == SVG_NS + "rect" and set(el.attrib) == {"x", "y", "width", "height"}, \
            f"{where}: an element this driver cannot read: {el.tag} {sorted(el.attrib)}"
        x, y = float(el.attrib["x"]) - ox, float(el.attrib["y"]) - oy
        w, h = float(el.attrib["width"]), float(el.attrib["height"])
        assert all(v == int(v) for v in (x, y, w, h)) and w > 0 and h > 0, \
            f"{where}: a rect is off the centred pixel grid"
        for py in range(int(y), int(y + h)):
            for px in range(int(x), int(x + w)):
                assert (px, py) not in pixels, f"{where}: pixel ({px},{py}) is painted twice"
                pixels.add((px, py))
    assert pixels == ink(grid), f"{where}: not the console's mark; rerun {rel(GENERATOR)}"
    fills = re.findall(r"fill:\s*(#[0-9A-Fa-f]{6})", text)
    assert fills == [NAVY, accent_hex()], \
        f"{where}: fills {fills}, expected navy then the console accent {accent_hex()}"
    if SHOW:
        print(f"--- {where}")
        print(ascii_art(pixels, len(grid[0]), len(grid)))


def test_files_are_what_the_generator_writes():
    spec = importlib.util.spec_from_file_location("make_pixel_svg", GENERATOR)
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    built = gen.build()
    assert set(built) == {LOCKUP_LIGHT, LOCKUP_DARK, FAVICON, *PAGES}, \
        f"the generator writes {sorted(rel(p) for p in built)}; this driver reads other files"
    for path, text in built.items():
        assert read(path) == text, \
            f"{rel(path)} is not what {rel(GENERATOR)} writes -- edited by hand, or not rerun"


def test_site_draws_no_glyph_art():
    for page in sorted(DOCS.rglob("*.html")):
        drawn = sorted({ch for ch in read(page) if "─" <= ch <= "▟"})
        assert not drawn, (f"{rel(page)} draws with box or block glyphs {drawn}; "
                           f"a phone's fallback font tears such art apart, use geometry")


CASES = [
    test_readme_lockups_are_the_console_masthead,
    test_site_hero_is_the_console_masthead,
    test_site_hero_takes_the_console_colours,
    test_favicon_is_the_mark,
    test_files_are_what_the_generator_writes,
    test_site_draws_no_glyph_art,
]


def main():
    if SHOW:
        grid = decode(console_rows())
        print("--- the console masthead, as printed")
        print(ascii_art(ink(grid), len(grid[0]), len(grid)))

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
    print("\nOK: every SVG form of the pixel logo is the console's masthead")
    return 0


def test_all():
    """The pytest entry point (#242): the whole driver as one collected test."""
    assert main() == 0


if __name__ == "__main__":
    sys.exit(main())
