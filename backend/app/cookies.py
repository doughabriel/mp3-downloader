"""yt-dlp authentication via cookies (Phase 4).

Cookies are the *only* way to reach age-restricted or member-only videos,
and they represent a personal session. Security model:

* ``cookies_from_browser`` — import from a local browser (chrome, edge,
  firefox, brave, chromium, opera). Convenient on a personal machine.
* ``cookies_file`` — a dedicated Netscape-format ``cookies.txt``.

Both are **honoured only when the app runs in a private mode**
(``APP_MODE`` = ``local`` or ``desktop``). In public ``web`` mode the
engine silently strips these options so a personal session is never used,
shared or leakable on a public server.

No cookie material is ever logged or sent to the frontend.
"""

from __future__ import annotations

import logging
import shutil
from typing import Any

log = logging.getLogger("mp3_downloader")

_VALID_BROWSERS = {
    "chrome", "chrome-beta", "chrome-dev", "chrome-canary",
    "chromium", "edge", "firefox", "opera", "brave", "vivaldi", "whale",
}


class CookieSource:
    def __init__(
        self,
        browser: str = "",
        cookies_file: str = "",
        enabled: bool = False,
        mode: str = "web",
    ):
        self.browser = (browser or "").lower().strip()
        self.cookies_file = (cookies_file or "").strip()
        self.mode = mode
        self.enabled = bool(enabled and (self.browser or self.cookies_file))
        if self.enabled:
            self._validate()

    # -- validation -------------------------------------------------------
    def _validate(self) -> None:
        if self.browser and self.browser not in _VALID_BROWSERS:
            log.warning("cookies: unknown browser %r (ignored); valid: %s",
                        self.browser, ", ".join(sorted(_VALID_BROWSERS)))
            self.browser = ""
        if self.cookies_file and not _path_exists(self.cookies_file):
            log.warning("cookies: cookies_file %r not found (ignored)", self.cookies_file)
            self.cookies_file = ""
        if not self.browser and not self.cookies_file:
            self.enabled = False

    # -- application -------------------------------------------------------
    def apply(self, opts: dict[str, Any]) -> dict[str, Any]:
        """Return the yt-dlp options dict with the appropriate cookie options
        added. When disabled, the input is returned unchanged."""
        out = dict(opts)
        if not self.enabled:
            return out
        if self.browser:
            # cookies-from-browser reads straight from the browser's cookie
            # store; it must be run locally with access to it.
            out["cookiesfrombrowser"] = (self.browser,)
            log.info("cookies: using browser '%s'", self.browser)
        if self.cookies_file:
            out["cookiefile"] = self.cookies_file
            log.info("cookies: using cookies file '%s'", self.cookies_file)
        return out

    @property
    def summary(self) -> str:
        """A short, human-readable description (no values that could leak)."""
        if self.enabled:
            parts = []
            if self.browser:
                parts.append(f"browser: {self.browser}")
            if self.cookies_file:
                parts.append("cookies.txt configurato")
            tag = "" if self.mode == "desktop" else f" (modalità {self.mode})"
            return "abilitati" + tag + " — " + ", ".join(parts)
        if self.mode in ("local", "desktop"):
            if self.browser or self.cookies_file:
                return "configurati ma non attivi (browser sconosciuto o file assente): controlla il log"
            return "disattivati (nessuna sorgente configurata in modalità locale)"
        if self.browser or self.cookies_file:
            return "configurati ma ignorati: modalità web pubblica"
        return "disattivati (modalità web pubblica)"


def _path_exists(raw: str) -> bool:
    from pathlib import Path

    p = Path(raw).expanduser()
    if p.is_absolute():
        return p.exists()
    # Relative paths resolve against the project root.
    return Path(__file__).resolve().parents[2].joinpath(raw).exists()


def cookie_source_for_mode(browser: str, cookies_file: str, mode: str, enabled: bool | None = None) -> CookieSource:
    """Build a :class:`CookieSource`, forcing it off in public ``web`` mode."""
    if enabled is None:
        enabled = mode in ("local", "desktop")
    src = CookieSource(browser=browser, cookies_file=cookies_file, enabled=enabled, mode=mode)
    if not enabled and (browser or cookies_file):
        log.warning("cookies configured but ignored: APP_MODE=%s is public", mode)
    return src


# Re-export for convenience / tests
__all__ = ["CookieSource", "cookie_source_for_mode", "shutil"]
