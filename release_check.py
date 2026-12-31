"""Is a newer release out? One request to GitHub, one version number back (#136, D-037).

This module decides what may come in from the network: whatever answers, only three
integers leave it, and only if the answer is the address of a release of this repository.
The app turns them into the startup notice (`ThoughtborneApp._check_for_release`).
"""
import re
from http.cookiejar import CookieJar, DefaultCookiePolicy

_RELEASES = "https://github.com/timwessels/thoughtborne-windows/releases/"
LATEST_URL = _RELEASES + "latest"

# [0-9] with fullmatch, because \d takes other scripts' digits and $ a trailing newline.
# Four digits at most, so the notice fits its frame.
_NUMBERS = r"([0-9]{1,4})\.([0-9]{1,4})\.([0-9]{1,4})"
_RELEASE = re.compile(re.escape(_RELEASES) + "tag/v" + _NUMBERS)
_INSTALLED = re.compile(_NUMBERS + r"(-?rc[0-9]{1,4})?(\+.*)?")


def installed_version(text):
    """config.VERSION as (key, shown), or None if it cannot be compared. The key sorts a
    release candidate before its final; a build suffix (+dev.50854a6) is ignored."""
    m = _INSTALLED.fullmatch(text or "")
    if not m:
        return None
    return (*map(int, m.group(1, 2, 3)), 0 if m[4] else 1), text.partition("+")[0]


def release_in(location):
    """The (major, minor, patch) of the release this address belongs to, or None."""
    m = _RELEASE.fullmatch(location or "")
    return tuple(map(int, m.groups())) if m else None


def latest_release():
    """Ask GitHub for the latest release: it answers with a redirect to that release's
    page. None if the answer names no release; raises if there is no answer."""
    import httpx    # here, so the module loads without it; the engines have loaded it
    answer = httpx.head(
        LATEST_URL, headers={"User-Agent": "Thoughtborne"}, timeout=5.0,
        follow_redirects=False,
        # Reads no cookies: over some malformed ones the standard library prints a
        # traceback to stderr, which is the console and the log.
        cookies=CookieJar(DefaultCookiePolicy(netscape=False)))
    # The status is not checked: the address has to match as a whole anyway, and a 303
    # instead of today's 302 would only silence the notice.
    return release_in(answer.headers.get("location"))
