"""Persistent desktop settings (Phase 4).

Stores user preferences that must survive restarts of the desktop app:

* ``download_dir``   — where MP3s are saved on the user's machine
* ``cookies_from_browser`` / ``cookies_file`` — optional auth sources
* ``spotify_sp_dc`` — Spotify session cookie for playlist extraction

Persisted as a small JSON file inside the user's profile (not the project
tree, so it survives rebuilds and is not committed). All values are local to
this machine — they are never sent to a public web backend.

File location:
* Windows: ``%APPDATA%\\mp3-downloader\\settings.json``
* Fallback: ``<project root>/downloads/.desktop-settings.json``
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path


def _settings_path() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            p = Path(appdata) / "mp3-downloader" / "settings.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            return p
    # Fallback (dev / non-Windows): keep it out of git via .gitignore.
    p = Path(__file__).resolve().parents[2] / "downloads" / ".desktop-settings.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class DesktopSettings:
    download_dir: str = ""
    cookies_from_browser: str = ""
    cookies_file: str = ""
    default_bitrate: str = "192"
    cookies_enabled: bool = True
    spotify_sp_dc: str = ""
    spotify_oauth_token: str = ""

    @staticmethod
    def default_download_dir() -> str:
        """Return the real user's Downloads folder path."""
        if sys.platform == "win32":
            # Use USERPROFILE which is reliable on Windows
            userprofile = os.environ.get("USERPROFILE", "")
            if userprofile:
                downloads = os.path.join(userprofile, "Downloads")
                if os.path.isdir(downloads):
                    return downloads
            # Fallback to standard location
            return os.path.join(os.environ.get("USERPROFILE", "C:\\Users\\Default"), "Downloads")
        # Linux/macOS
        home = Path.home()
        downloads = home / "Downloads"
        if downloads.is_dir():
            return str(downloads)
        return str(home / "Music" / "YouTube MP3")


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self._path = path or _settings_path()

    def load(self) -> DesktopSettings:
        try:
            # utf-8-sig: a leading BOM (added by Notepad or any editor that
            # saves "UTF-8 with BOM") must not make json.loads fail, which
            # would silently drop the persisted cookie/dir on the next start.
            raw = json.loads(self._path.read_text(encoding="utf-8-sig"))
            return DesktopSettings(
                download_dir=raw.get("download_dir", ""),
                cookies_from_browser=raw.get("cookies_from_browser", ""),
                cookies_file=raw.get("cookies_file", ""),
                default_bitrate=raw.get("default_bitrate", "192"),
                cookies_enabled=raw.get("cookies_enabled", True),
                spotify_sp_dc=raw.get("spotify_sp_dc", ""),
            )
        except (OSError, ValueError):
            return DesktopSettings()

    def save(self, s: DesktopSettings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(
                {
                    "download_dir": s.download_dir,
                    "cookies_from_browser": s.cookies_from_browser,
                    "cookies_file": s.cookies_file,
                    "default_bitrate": s.default_bitrate,
                    "cookies_enabled": s.cookies_enabled,
                    "spotify_sp_dc": s.spotify_sp_dc,
                    "spotify_oauth_token": s.spotify_oauth_token,
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    def path(self) -> str:
        return str(self._path)


# Global instance for Phase 4 desktop settings (shared across the app)
desktop_store = SettingsStore()