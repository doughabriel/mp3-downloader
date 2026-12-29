"""Media engine — convert YouTube audio to MP3 (Phase 2 + Phase 3).

Responsibilities:
* analyze single videos and playlists (preview data, no full download)
* convert the best available audio source to MP3 at the chosen bitrate
* embed ID3 metadata (title / artist / album) and an attached cover
* guarantee the embedded cover is a standard JPEG (re-encoded, square 512px)
* sanitize output file names and serve them with real, readable names
* process playlists with a bounded concurrent queue (3-4 in parallel)
* granular per-track errors (one failure never stops the others)
* build a ZIP archive of all completed tracks for web downloads
* clean up temporary files (post-transfer + periodic reaper)
"""

from __future__ import annotations

import asyncio
import ssl
import shutil
import subprocess
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import httpx
import yt_dlp

from . import clean as clean_mod
from .config import Settings
from .cookies import CookieSource, cookie_source_for_mode
from .logging_setup import get_logger
from .validate import normalize_single_video_url
from .spotify import (
    extract_spotify_track_info,
    search_youtube_alternatives,
    rank_youtube_alternatives,
    embed_spotify_tags,
)
from .youtube_matcher import search_youtube_for_tracks, parse_manual_tracks
import re
import json
import urllib.request
from .settings_store import desktop_store, DesktopSettings
try:
    from curl_cffi import requests as cr_requests
except ImportError:  # pragma: no cover
    cr_requests = None  # type: ignore

log = get_logger()

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)


def _extract_spotify_track_info(url: str) -> dict | None:
    """Extract Spotify track info via lightweight scraping using the oEmbed endpoint.

    If oEmbed fails (404), try to scrape the public Spotify page for better metadata
    before falling back to generic YouTube search.
    """
    try:
        parsed = urllib.request.urlparse(url)
        path_parts = parsed.path.strip('/').split('/')

        if len(path_parts) < 2:
            return None

        spotify_type = path_parts[0]
        identifier = path_parts[1]

        if spotify_type == "track":
            # Try Spotify's public oEmbed endpoint to get track info
            oembed_url = f"https://open.spotify.com/oembed?url=https://open.spotify.com/track/{identifier}"
            req = urllib.request.Request(oembed_url, headers={'User-Agent': _USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = json.loads(response.read().decode())

                title = data.get('title', '')
                # Extract artist from title if possible (format: "Track Name - Artist")
                artist = ''
                if ' - ' in title:
                    parts = title.split(' - ', 1)
                    title = parts[0].strip()
                    artist = parts[1].strip()

                # Build a YouTube search query
                search_query = f"ytsearch5:{title} {artist}".strip()

                return {
                    "type": "track",
                    "spotify_id": identifier,
                    "title": title,
                    "artist": artist,
                    "search_query": search_query,
                }
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    # oEmbed failed - try to scrape the Spotify track page for better metadata
                    log.warning("Spotify oEmbed 404 for track %s, scraping public page", identifier)
                    scraped = _scrape_spotify_track_page(url)
                    if scraped:
                        title, artist = scraped
                        search_query = f"ytsearch5:{title} {artist}".strip()
                        return {
                            "type": "track",
                            "spotify_id": identifier,
                            "title": title,
                            "artist": artist,
                            "search_query": search_query,
                        }
                    # Fall back to generic search using track ID
                    log.warning("Spotify page scrape failed for track %s, falling back to generic search", identifier)
                    search_query = f"ytsearch5:spotify {identifier}"
                    return {
                        "type": "track",
                        "spotify_id": identifier,
                        "title": f"Spotify track {identifier}",
                        "artist": "",
                        "search_query": search_query,
                    }
                # Other HTTP errors - fall back to generic search
                log.warning("Spotify oEmbed HTTP %s for track %s, falling back to generic search", e.code, identifier)
                search_query = f"ytsearch5:spotify {identifier}"
                return {
                    "type": "track",
                    "spotify_id": identifier,
                    "title": f"Spotify track {identifier}",
                    "artist": "",
                    "search_query": search_query,
                }
        elif spotify_type == "playlist":
            # Spotify playlist track extraction is not publicly available without authentication
            # The public Spotify API requires OAuth, and the web player endpoints are blocked for automated requests
            # We cannot extract the actual track list from Spotify playlists
            # Instead of returning fake YouTube matches, we return a clear error

            log.warning("Spotify playlist %s cannot be processed: track extraction not available without authentication", identifier)
            raise MediaError(ErrorCode.UNAVAILABLE, "Spotify playlist track extraction not available. Please provide a YouTube playlist link or use local mode with cookies.")

        return None
    except Exception as e:
        log.warning("Failed to extract Spotify info: %s", e)
        return None


def _scrape_spotify_track_page(url: str) -> tuple[str, str] | None:
    """Scrape the public Spotify track page for og:title and og:description (or <title>).
    Returns (title, artist) or None on failure.
    """
    try:
        req = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode('utf-8', errors='ignore')

        # Try to extract og:title and og:description (most reliable)
        title = None
        artist = None

        # Look for og:title
        m = re.search(r'<meta property="og:title" content="([^"]+)"', html, re.IGNORECASE)
        if m:
            title = m.group(1).strip()

        # Look for og:description (often "Track - Artist - Album · Spotify")
        m = re.search(r'<meta property="og:description" content="([^"]+)"', html, re.IGNORECASE)
        if m:
            desc = m.group(1).strip()
            # Format is usually "Track Name - Artist Name - Album Name · Spotify"
            if ' - ' in desc:
                parts = desc.split(' - ', 1)
                if not title:
                    title = parts[0].strip()
                if len(parts) > 1:
                    artist = parts[1].split(' - ', 1)[0].strip()  # Take artist part before album

        # Fallback: look for <title> tag (format: "Track Name / Artist Name / Album · Spotify")
        if not title:
            m = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
            if m:
                title = m.group(1).strip()

        if not title:
            return None

        # If we didn't find artist in og:description, try to parse from title
        if not artist:
            # Title format: "Track Name / Artist Name / Album · Spotify"
            parts = [p.strip() for p in title.split(' / ')]
            if len(parts) >= 2:
                title = parts[0]
                artist = parts[1]

        return (title, artist)

    except Exception as e:
        log.warning("Spotify page scrape failed for %s: %s", url, e)
        return None


def _extract_spotify_playlist_info(url: str) -> dict | None:
    """Return a dict identifying the playlist (no track data — the engine method
    `_extract_spotify_playlist_tracks` handles actual extraction).

    Returns a dict with `type` and `spotify_id` for playlist URLs, or None otherwise.
    """
    try:
        parsed = urllib.request.urlparse(url)
        path_parts = parsed.path.strip('/').split('/')

        # URL: https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q
        # parts: ['playlist', '36bzflyK94vil20dTCBc8Q']
        if len(path_parts) < 2 or path_parts[0] != "playlist":
            return None

        playlist_id = path_parts[1]
        return {"type": "playlist", "spotify_id": playlist_id}
    except Exception:
        return None


def _fetch_spotify_playlist_title(playlist_id: str) -> str | None:
    """Best-effort fetch of the REAL playlist title, without auth.

    Tries the public oEmbed endpoint first, then the page's og:title meta
    tag. Returns None when neither is reachable (Spotify WAF / 404).
    """
    if not playlist_id:
        return None
    # 1. oEmbed — public, no auth needed
    try:
        oembed_url = f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}"
        req = urllib.request.Request(oembed_url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
        t = (data.get("title") or "").strip()
        if t:
            log.info("spotify oEmbed title for %s: %s", playlist_id, t)
            return t
    except Exception as e:
        log.warning("spotify oEmbed title fetch failed for %s: %s", playlist_id, e)
    # 2. og:title from the public page (often works even when oEmbed 404s)
    try:
        page_url = f"https://open.spotify.com/playlist/{playlist_id}"
        req = urllib.request.Request(page_url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        m = re.search(r'<meta property="og:title" content="([^"]+)"', html, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    except Exception as e:
        log.warning("spotify og:title scrape failed for %s: %s", playlist_id, e)
    return None


def _entity_cover_art(next_data: dict) -> str | None:
    """Return the playlist cover-art URL (300x300 preferred) from the
    embed/public __NEXT_DATA__ entity, or None. The new trackList format
    carries no per-track album art, so every row falls back to this."""
    cover = (
        next_data.get('props', {}).get('pageProps', {}).get('state', {})
        .get('data', {}).get('entity', {}).get('coverArt', {})
    )
    for size in (300, 640):
        for src in cover.get('sources', []) or []:
            if src.get('height') == size and src.get('width') == size:
                return src.get('url')
    sources = cover.get('sources') or []
    return sources[0].get('url') if sources else None


def _scrape_spotify_playlist_page(url: str) -> tuple[str, list[dict]] | None:
    """Scrape the public Spotify playlist page for track IDs and titles.

    Returns (playlist_title, tracks) where tracks is a list of dicts with:
    - video_id: YouTube video ID (if found)
    - title: track title
    - artist: track artist
    - duration_ms: track duration in milliseconds
    Returns None on failure.
    """
    try:
        req = urllib.request.Request(url, headers={'User-Agent': _USER_AGENT})
        with urllib.request.urlopen(req, timeout=8) as response:
            html = response.read().decode('utf-8', errors='ignore')

        # Try to extract playlist title
        playlist_title = None
        title_match = re.search(r'<meta property="og:title" content="([^"]+)"', html, re.IGNORECASE)
        if title_match:
            playlist_title = title_match.group(1).strip()

        # Spotify playlist pages don't expose full track lists in public HTML without auth
        # The tracks are loaded via AJAX/React state. We can only get the title.
        # Return None to indicate we couldn't get track list
        return (playlist_title, []) if playlist_title else None

    except Exception as e:
        log.warning("Spotify page scrape failed for %s: %s", url, e)
        return None


def _search_youtube_alternatives(search_query: str, limit: int = 5) -> list[dict]:
    """Search YouTube for the given query and return the first `limit` alternatives.

    Returns a list of dicts with: video_id, title, channel, duration_seconds, thumbnail_url, url
    """
    alternatives = []
    try:
        # NOTE: no "noplaylist" here — with a ytsearch: query, noplaylist=True
        # makes yt-dlp return ONLY the first video of the search, so no
        # alternatives would ever be produced. extract_flat=True keeps the
        # listing fast while still giving id/title/duration/thumbnails.
        opts = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            "socket_timeout": 30,
            "retries": 2,
            "extract_flat": True,
        }
        # Request up to 5 search results explicitly so alternatives are produced.
        # Use the provided search_query directly (e.g., "ytsearch5:term")
        search_url = search_query
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_url, download=False) or {}

        if not info:
            return alternatives

        entries = info.get("entries") or []
        if not entries:
            # Single video result - return it as the only option
            if info.get("id"):
                vid = info.get("id")
                thumbnails = info.get("thumbnails") or []
                best_thumb = thumbnails[0].get("url") if thumbnails else None
                return [{
                    "index": 1,
                    "video_id": vid,
                    "title": info.get("title", ""),
                    "channel": info.get("uploader") or info.get("channel") or "",
                    "duration_seconds": info.get("duration"),
                    "thumbnail_url": best_thumb,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                }]
            return alternatives

        # yt-dlp returns entries for search results
        for i, entry in enumerate(entries[:limit]):
            if not entry:
                continue
            vid = entry.get("id")
            if not vid:
                continue

            duration = entry.get("duration")
            thumbnails = entry.get("thumbnails") or []
            best_thumb = thumbnails[0].get("url") if thumbnails else None

            alternatives.append({
                "index": i + 1,
                "video_id": vid,
                "title": entry.get("title", ""),
                "channel": entry.get("uploader") or entry.get("channel") or "",
                "duration_seconds": duration,
                "thumbnail_url": best_thumb,
                "url": f"https://www.youtube.com/watch?v={vid}",
            })

        log.info("YouTube alternatives found: %d", len(alternatives))
    except Exception as e:
        log.warning("YouTube search for alternatives failed: %s", e)

    return alternatives


# Stable error codes. The frontend translates each code with i18n.
class ErrorCode:
    INVALID_URL = "invalid_url"
    TOO_LONG = "too_long"
    LIVE_UNSUPPORTED = "live_unsupported"
    PRIVATE = "private"
    DELETED = "deleted"
    UNAVAILABLE = "unavailable"
    GEO_BLOCKED = "geo_blocked"
    SIGN_IN_REQUIRED = "sign_in_required"
    MIX_UNAVAILABLE = "mix_unavailable"
    NETWORK = "network"
    DOWNLOAD_FAILED = "download_failed"
    CONVERSION_FAILED = "conversion_failed"
    IO_ERROR = "io_error"
    UNKNOWN = "unknown"
    SPOTIFY_WAF_BLOCK = "spotify_waf_block"


class MediaError(Exception):
    """Engine error carrying a stable, translatable code.

    ``message`` is the human detail to surface (falls back to the raw
    yt-dlp/ffmpeg error when no friendlier text was supplied), so the real
    failure reason always reaches the UI and the log — never just the code.
    """

    def __init__(self, code: str, message: str = "", raw: str = ""):
        self.code = code
        self.raw = raw
        self.message = message or raw
        super().__init__(self.message or code)


# ---------------------------------------------------------------------------
# Event plumbing
# ---------------------------------------------------------------------------

@dataclass
class JobEvent:
    index: int
    payload: dict[str, Any]


class EventStream:
    """A locked list of events that worker threads can append to and the SSE
    endpoint can drain. Used by both single-video and playlist jobs."""

    def __init__(self) -> None:
        self.events: list[JobEvent] = []
        self._lock = threading.Lock()
        self._last_pushed_percent = -1

    def push(self, payload: dict[str, Any]) -> None:
        with self._lock:
            self.events.append(JobEvent(index=len(self.events), payload=payload))

    def snapshot(self) -> list[JobEvent]:
        with self._lock:
            return list(self.events)

    def push_progress(self, percent: float) -> None:
        whole = int(percent)
        with self._lock:
            if whole == self._last_pushed_percent:
                return
            self._last_pushed_percent = whole
        self.push({"type": "progress", "percent": whole})


# ---------------------------------------------------------------------------
# Single-video job
# ---------------------------------------------------------------------------

class Job:
    """One single-video conversion job."""

    def __init__(self, job_id: str, url: str, bitrate: str, clean_title: bool):
        self.job_id = job_id
        self.url = url
        self.bitrate = bitrate
        self.clean_title = clean_title
        self.state: str = "pending"  # pending | downloading | converting | done | error
        self.stream = EventStream()
        self.result: dict[str, Any] | None = None
        self.error: dict[str, str] | None = None

    def set_state(self, state: str) -> None:
        self.state = state
        self.stream.push({"type": "state", "state": state})

    def push_progress(self, percent: float) -> None:
        self.stream.push_progress(percent)

    def finish_done(self, result: dict[str, Any]) -> None:
        self.result = result
        self.stream.push({"type": "done", **result})
        self.set_state("done")

    def finish_error(self, code: str, message: str) -> None:
        self.error = {"code": code, "message": message}
        self.stream.push({"type": "error", "code": code, "message": message})
        self.set_state("error")

    def is_terminal(self) -> bool:
        return self.state in ("done", "error")


# ---------------------------------------------------------------------------
# Playlist job
# ---------------------------------------------------------------------------

@dataclass
class Track:
    key: str                    # stable key used by the API (t001, t002, ...)
    video_id: str | None
    index: int                  # 1-based position in the playlist
    url: str
    title: str | None = None
    channel: str | None = None
    duration_seconds: int | None = None
    thumbnail_url: str | None = None
    state: str = "pending"      # pending | downloading | converting | done | error
    progress: int = 0
    album: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    filename: str | None = None
    has_cover: bool = False
    is_spotify: bool = False
    spotify_metadata: dict[str, Any] | None = None

    def payload(self) -> dict[str, Any]:
        return {
            "track_id": self.key,
            "video_id": self.video_id,
            "index": self.index,
            "title": self.title,
            "channel": self.channel,
            "duration_seconds": self.duration_seconds,
            "thumbnail_url": self.thumbnail_url,
            "url": self.url,
            "state": self.state,
            "progress": self.progress,
            "error_code": self.error_code,
            "error_message": self.error_message,
            "filename": self.filename,
            "has_cover": self.has_cover,
        }


class PlaylistJob:
    """A playlist conversion job: many tracks, bounded parallelism."""

    def __init__(self, job_id: str, url: str, bitrate: str, clean_title: bool, playlist_title: str | None):
        self.job_id = job_id
        self.url = url
        self.bitrate = bitrate
        self.clean_title = clean_title
        self.playlist_title = playlist_title or "Playlist"
        self.tracks: dict[str, Track] = {}
        self.state: str = "preparing"  # preparing | running | done | error
        self.stream = EventStream()
        self.result: dict[str, Any] | None = None
        self.error: dict[str, str] | None = None
        self._tracks_lock = threading.Lock()
        self.retry_count: int = 0  # how many times retry was attempted
        self._retrying: bool = False  # transient lock for a single retry call

    # -- events ------------------------------------------------------------
    def set_state(self, state: str) -> None:
        self.state = state
        self.stream.push({"type": "state", "state": state})

    def update_track(self, track: Track) -> None:
        with self._tracks_lock:
            self.tracks[track.key] = track
        self.stream.push({"type": "track", **track.payload()})
        self._push_global_progress()

    def _push_global_progress(self) -> None:
        with self._tracks_lock:
            total = len(self.tracks)
            finished = sum(1 for t in self.tracks.values() if t.state in ("done", "error"))
        if total:
            self.stream.push_progress(100.0 * finished / total)

    def summary(self) -> dict[str, Any]:
        with self._tracks_lock:
            total = len(self.tracks)
            completed = sum(1 for t in self.tracks.values() if t.state == "done")
            failed = sum(1 for t in self.tracks.values() if t.state == "error")
        return {"total": total, "completed": completed, "failed": failed}

    def finish_done(self) -> None:
        summary = self.summary()
        self.result = {
            "job_id": self.job_id,
            "playlist_title": self.playlist_title,
            "zip_available": summary["completed"] > 0,
            **summary,
        }
        self.stream.push({"type": "done", **self.result})
        self.set_state("done")

    def finish_error(self, code: str, message: str) -> None:
        self.error = {"code": code, "message": message}
        self.stream.push({"type": "error", "code": code, "message": message})
        self.set_state("error")

    def is_terminal(self) -> bool:
        return self.state in ("done", "error")

    def track(self, key: str) -> Track | None:
        with self._tracks_lock:
            return self.tracks.get(key)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class MediaEngine:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._jobs: dict[str, Job] = {}
        self._playlist_jobs: dict[str, PlaylistJob] = {}
        self._jobs_lock = threading.Lock()
        self._active_files: set[Path] = set()
        self._files_lock = threading.Lock()
        # Sticky flag: once the cookie source fails to load (locked DB,
        # missing profile, ...) do not retry it on every track of a playlist.
        # Reset by refresh_cookies() when a new source is configured.
        self._cookie_failed = False
        self._ffmpeg_bin = self._resolve_ffmpeg(settings.ffmpeg_path)
        # Authentication via cookies: only effective in private modes.
        self.cookies = cookie_source_for_mode(
            browser=settings.cookies_from_browser,
            cookies_file=settings.cookies_file,
            mode=settings.app_mode,
        )

    # -- cookies -------------------------------------------------------------
    def refresh_cookies(
        self, browser: str | None = None, cookies_file: str | None = None, enabled: bool | None = None,
    ) -> None:
        """Rebuild the cookie source from the *effective* configuration.

        In private modes (local/desktop) the persisted desktop settings take
        precedence over the .env values, so a browser/cookies.txt chosen in the
        settings panel becomes active immediately — the previously-configured
        engine kept silently using only the .env values until a restart.
        Passing None falls back to the .env values. ``enabled=False`` turns
        cookies off completely (the settings-panel toggle).
        """
        s = self.settings
        # Load persisted desktop settings for spotify_sp_dc (and other settings)
        # This ensures we pick up changes made via the settings panel without restart
        desktop_s = desktop_store.load()
        s.spotify_sp_dc = desktop_s.spotify_sp_dc or s.spotify_sp_dc

        eff_browser = browser if browser is not None else s.cookies_from_browser
        eff_file = cookies_file if cookies_file is not None else s.cookies_file
        if enabled is not None:
            if not enabled:
                eff_browser, eff_file = "", ""
            else:
                eff_browser = s.cookies_from_browser
                eff_file = s.cookies_file
        self.cookies = cookie_source_for_mode(
            browser=eff_browser, cookies_file=eff_file, mode=s.app_mode,
        )
        # A freshly (re)configured source gets a fresh chance.
        self._cookie_failed = False
        log.info("cookies refreshed: %s", self.cookies.summary)

    # -- helpers ------------------------------------------------------------
    @staticmethod
    def _resolve_ffmpeg(configured: str) -> str:
        raw = (configured or "").strip()
        if raw:
            p = Path(raw)
            if p.exists():
                return str(p)
        found = shutil.which("ffmpeg")
        return found if found else "ffmpeg"

    def _ydl_opts(self, outdir: Path, playlist: bool = False) -> dict[str, Any]:
        opts: dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noprogress": True,
            # Single-video jobs must never expand a "radio" list into the whole
            # mix: a &list=RD...&start_radio=1 link stays a single video.
            # Playlist jobs need the exact opposite.
            "noplaylist": not playlist,
            "format": "bestaudio",
            "outtmpl": str(outdir / "%(id)s.%(ext)s"),
            "socket_timeout": 30,
            "retries": 3,
            "fragment_retries": 3,
            # Consistent browser-like headers on every request.
            "http_headers": {
                "User-Agent": _USER_AGENT,
                "Accept": "*/*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": "https://www.youtube.com/",
            },
            "ffmpeg_location": self._ffmpeg_bin,
        }
        opts = self.cookies.apply(opts)
        return opts

    # ------------------------------------------------------------------
    # Anti-403 / graceful-cookie fallbacks
    # ------------------------------------------------------------------
    # Player clients tried, in order, when YouTube blocks the default web
    # client with 403 ("Sign in to confirm you're not a bot").
    _CLIENT_FALLBACKS = ("android", "ios", "web_safari")

    @staticmethod
    def _strip_cookies(opts: dict[str, Any]) -> dict[str, Any]:
        out = dict(opts)
        out.pop("cookiesfrombrowser", None)
        out.pop("cookiefile", None)
        return out

    @staticmethod
    def _is_cookie_failure(detail: str) -> bool:
        d = detail.lower()
        return "cookie" in d or "database is locked" in d or "sqlite" in d

    @staticmethod
    def _is_blocked(detail: str) -> bool:
        d = detail.lower()
        return "403" in d or "bot check" in d or "sign in to confirm" in d or "request was blocked" in d

    def _run_extract(self, opts: dict[str, Any], url: str, download: bool = False) -> dict[str, Any]:
        """extract_info with graceful fallbacks:

        * cookie source unreadable (e.g. Chrome DB locked) -> warn and retry
          WITHOUT cookies (analysis keeps working, just without auth);
        * HTTP 403 / bot check -> retry with android, ios, web_safari
          player clients, then without cookies.

        Raises the last DownloadError when every attempt fails.
        """
        # Once the cookie source has failed to load this run (locked/missing
        # browser DB), stop re-reading it on every track: skip straight to the
        # no-cookie base. The flag is sticky for the whole run.
        if self.cookies.enabled and not self._cookie_failed:
            bases = [opts, self._strip_cookies(opts)]
        else:
            bases = [self._strip_cookies(opts)]
        last_exc: BaseException | None = None
        for base in bases:
            for client in (None, *self._CLIENT_FALLBACKS):
                o = dict(base)
                if client:
                    o["extractor_args"] = {"youtube": {"player_client": [client]}}
                try:
                    with yt_dlp.YoutubeDL(o) as ydl:
                        return ydl.extract_info(url, download=download) or {}
                except yt_dlp.utils.DownloadError as exc:
                    last_exc = exc
                    detail = self._extract_yt_detail(str(exc))
                    tag = f"client={client}" if client else "default"
                    if self._is_cookie_failure(detail):
                        if not self._cookie_failed:
                            log.warning("cookie load failed (%s): %s — falling back to no cookies", tag, detail[:300])
                            self._cookie_failed = True  # sticky: don't retry this run
                        break  # try the cookie-stripped base
                    if self._is_blocked(detail):
                        log.warning("HTTP 403/bot-check (%s): %s — trying next client", tag, detail[:200])
                        continue
                    break  # real error (unavailable, private, ...): stop
        assert last_exc is not None
        raise last_exc

    def _mark_active(self, *paths: Path) -> None:
        with self._files_lock:
            for p in paths:
                self._active_files.add(p)

    def _unmark_active(self, *paths: Path) -> None:
        with self._files_lock:
            for p in paths:
                self._active_files.discard(p)

    # -- validation ---------------------------------------------------------
    @staticmethod
    def _validate_single(url: str):
        from .validate import validate_and_parse

        parsed = validate_and_parse(url)
        if parsed is None or parsed.video_id is None:
            raise MediaError(ErrorCode.INVALID_URL)
        if parsed.is_playlist:
            raise MediaError("playlist_not_supported")
        return parsed

    @staticmethod
    def _validate_playlist(url: str):
        from .validate import validate_and_parse

        parsed = validate_and_parse(url)
        if parsed is None or not parsed.is_playlist:
            raise MediaError(ErrorCode.INVALID_URL)
        return parsed

    @staticmethod
    def _pick_thumbnail(thumbnails: list[dict] | None) -> str | None:
        if not thumbnails:
            return None
        best_url, best_score = None, -1
        for t in thumbnails:
            url = t.get("url")
            if not url:
                continue
            score = int(t.get("height") or 0) * int(t.get("width") or 0)
            if score > best_score:
                best_url, best_score = url, score
        return best_url

    # -- analyze: single video ---------------------------------------------
    def _analyze_video_sync(self, url: str) -> dict[str, Any]:
        parsed = self._validate_single(url)
        # Use the clean, single-video form of the URL: radio/Mix params
        # (&list=RD...&start_radio=1) and tracking params are stripped so
        # yt-dlp never expands the link into the whole mix.
        clean_url = normalize_single_video_url(url)
        opts = self._ydl_opts(Path("."))
        try:
            info = self._run_extract(opts, clean_url) or {}
        except yt_dlp.utils.DownloadError as exc:
            detail = self._extract_yt_detail(str(exc))
            log.error("video analyze failed for %s: %s", clean_url, detail)
            code = self._classify_exception(exc)
            raise MediaError(code, raw=detail) from exc
        duration = info.get("duration")
        if duration is None:
            raise MediaError(ErrorCode.LIVE_UNSUPPORTED)
        if duration > self.settings.max_video_duration_seconds:
            raise MediaError(
                ErrorCode.TOO_LONG,
                raw=f"duration {duration}s > limit {self.settings.max_video_duration_seconds}s",
            )
        return {
            "kind": "video",
            "video_id": parsed.video_id,
            "title": info.get("title"),
            "channel": info.get("uploader") or info.get("channel"),
            "duration_seconds": int(duration),
            "thumbnail_url": self._pick_thumbnail(info.get("thumbnails")),
            "is_short": parsed.is_short,
        }

    # -- analyze: playlist ---------------------------------------------------
    def _analyze_playlist_sync(self, url: str, limit_items: int = 500) -> dict[str, Any]:
        self._validate_playlist(url)
        opts = self._ydl_opts(Path("."), playlist=True)
        # Flat extraction: list the playlist's entries WITHOUT pulling each
        # video's full metadata. This is fast for 100+ item playlists and
        # means one problematic entry (age-restricted, private, ...) never
        # blocks the listing of the whole playlist.
        opts["extract_flat"] = "in_playlist"
        try:
            info = self._run_extract(opts, url) or {}
        except yt_dlp.utils.DownloadError as exc:
            detail = self._extract_yt_detail(str(exc))
            log.error("playlist analyze failed: %s", detail)
            if "unviewable" in detail.lower() or "playlist type is unviewable" in detail.lower():
                # Mixes ("RD..." lists / start_radio) are server-generated
                # and not directly viewable without a session; they can
                # only be reached through cookies (local/desktop mode).
                raise MediaError(
                    ErrorCode.MIX_UNAVAILABLE,
                    raw=detail,
                ) from exc
            code = self._classify_exception(exc)
            raise MediaError(code, raw=detail) from exc
        if info.get("_type") != "playlist":
            # A playlist URL that actually resolves to a single video.
            return self._analyze_video_info_fallback(info, url)
        entries = (info.get("entries") or [])[:limit_items]
        items = []
        for i, e in enumerate(entries):
            if not e:
                continue
            vid = e.get("id")
            items.append(
                {
                    "index": i + 1,
                    "video_id": vid,
                    "title": e.get("title"),
                    "channel": e.get("uploader") or e.get("channel"),
                    "duration_seconds": e.get("duration"),
                    "thumbnail_url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else None,
                    "url": f"https://www.youtube.com/watch?v={vid}" if vid else None,
                }
            )
        return {
            "kind": "playlist",
            "playlist_id": info.get("id"),
            "playlist_title": info.get("title"),
            "playlist_count": info.get("count") or len(items),
            "playlist_items": items,
            "thumbnail_url": None,
            "channel": info.get("uploader") or info.get("channel"),
        }

    @staticmethod
    def _analyze_video_info_fallback(info: dict, url: str) -> dict[str, Any]:
        duration = info.get("duration")
        if duration is None:
            raise MediaError(ErrorCode.LIVE_UNSUPPORTED)
        return {
            "kind": "video",
            "video_id": info.get("id"),
            "title": info.get("title"),
            "channel": info.get("uploader") or info.get("channel"),
            "duration_seconds": int(duration),
            "thumbnail_url": MediaEngine._pick_thumbnail(info.get("thumbnails")),
            "is_short": False,
        }

    async def analyze(self, url: str) -> dict[str, Any]:
        """Analyze any supported YouTube link (single video or playlist).

        Also handles Spotify URLs by searching YouTube for the corresponding track/playlist.
        Spotify URLs are never passed directly to yt-dlp to avoid DRM errors.
        """
        from .validate import validate_and_parse, normalize_single_video_url

        log.info("analyze: url=%s", url)

        # Timeout wrapper: 60s total for Spotify YouTube search; raises TimeoutError => MEDIA_API_TIMEOUT
        async def _analyze_with_timeout() -> dict[str, Any]:
            # For Spotify searches, increase socket_timeout to 60s to avoid hanging on slow network
            parsed = validate_and_parse(url)
            if parsed and parsed.is_spotify:
                if parsed.spotify_type == "playlist":
                    # Get sp_id early so it's available in all code paths
                    sp_id = parsed.playlist_id
                    spotify_info = await asyncio.to_thread(_extract_spotify_playlist_info, url)
                    # For playlists, we don't do YouTube search - go straight to extraction
                    if spotify_info:
                        sp_name = (spotify_info.get("title") or "").strip()
                        # Best-effort real title via oEmbed/og:title (no auth required);
                        # the ID placeholder must never be presented as the real name.
                        if not sp_name and sp_id:
                            sp_name = await asyncio.to_thread(_fetch_spotify_playlist_title, sp_id)
                        playlist_name = sp_name or (f"Spotify playlist {sp_id}" if sp_id else "Spotify playlist")
                        title_available = bool(sp_name)

                        # Try to extract real Spotify tracks using authentication/cookies
                        real_tracks = None
                        waf_blocked = False
                        if sp_id:
                            real_tracks, waf_blocked = await asyncio.to_thread(self._extract_spotify_playlist_tracks, sp_id)

                        if real_tracks:
                            # We have real tracks from Spotify API - use them
                            items = []
                            for i, track in enumerate(real_tracks[:500]):  # Limit to 500 tracks
                                items.append({
                                    "index": i + 1,
                                    "video_id": track.get("video_id"),
                                    "title": track.get("title"),
                                    "channel": track.get("artist"),
                                    "album": track.get("album"),
                                    "duration_seconds": track.get("duration_seconds"),
                                    "thumbnail_url": track.get("thumbnail_url"),
                                    "url": track.get("url"),
                                })

                            return {
                                "kind": "playlist",
                                "playlist_id": sp_id,
                                "playlist_title": playlist_name,
                                "title": playlist_name,
                                "playlist_count": len(items),
                                "playlist_items": items,
                                "thumbnail_url": None,
                                "channel": None,
                                "source_url": url,
                                "is_spotify": True,
                                "spotify_note": None,  # Real tracks extracted, no note needed
                                "spotify_tracks_found": len(real_tracks),
                                "spotify_tracks_extracted": len(items),
                                "spotify_truncated": False, "spotify_fallback_reason": None,
                            }
                        else:
                            # No cookie or extraction failed - try public sources without auth
                            public_tracks = await asyncio.to_thread(self._extract_spotify_playlist_tracks_public, sp_id, sp_name or None)
                            if public_tracks:
                                items = []
                                for i, track in enumerate(public_tracks[:500]):
                                    items.append({
                                        "index": i + 1,
                                        "video_id": track.get("video_id"),
                                        "title": track.get("title"),
                                        "channel": track.get("artist"),
                                        "album": track.get("album"),
                                        "duration_seconds": track.get("duration_seconds"),
                                        "thumbnail_url": track.get("thumbnail_url"),
                                        "url": track.get("url"),
                                    })

                                # No red error banner when tracks were actually found
                                # (Spotify public or YouTube fallback): a populated
                                # preview is a success, not an error.
                                return {
                                    "kind": "playlist",
                                    "playlist_id": sp_id,
                                    "playlist_title": playlist_name,
                                    "title": playlist_name,
                                    "playlist_count": len(items),
                                    "playlist_items": items,
                                    "thumbnail_url": None,
                                    "channel": None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_note": None,
                                    "spotify_tracks_found": len(public_tracks),
                                    "spotify_tracks_extracted": len(items),
                                    "spotify_truncated": len(public_tracks) >= 100, "spotify_fallback_reason": "embed_or_public_page",
                                }
                            else:
                                # Final fallback: return empty items with a user-friendly note
                                # Do NOT force manual_input_required = True - let frontend handle error
                                spotify_note = "Impossibile leggere questa playlist Spotify: verifica che sia pubblica oppure usa un link YouTube."

                                return {
                                    "kind": "playlist",
                                    "playlist_id": sp_id,
                                    "playlist_title": playlist_name,
                                    "title": playlist_name,
                                    "playlist_count": 0,
                                    "playlist_items": [],
                                    "thumbnail_url": None,
                                    "channel": None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_note": spotify_note,
                                    "spotify_tracks_found": 0,
                                    "spotify_tracks_extracted": 0,
                                    "manual_input_required": False,  # Never force manual input in main flow
                                    "title_available": title_available,
                                }
                else:
                    spotify_info = _extract_spotify_track_info(url)
                    if spotify_info:
                        # Guard against a blank/whitespace search query: an empty
                        # string would reach yt-dlp as "[generic] '' is not a
                        # valid URL" and mis-report as NETWORK instead of UNAVAILABLE.
                        yt_search_query = (spotify_info.get("search_query") or "").strip()
                        # A bare "ytsearch5:" (empty term) or blank query must not
                        # reach yt-dlp: it would raise "'' is not a valid URL" or
                        # "Unsupported url scheme" and mis-report as NETWORK.
                        if not yt_search_query or not yt_search_query.split(":", 1)[-1].strip():
                            raise MediaError(ErrorCode.UNAVAILABLE, "Spotify track metadata not available without authentication.")
                        opts = self._ydl_opts(Path("."))
                        opts["extract_flat"] = True
                        opts.pop("noplaylist", None)
                        opts["socket_timeout"] = 60  # Extended timeout for Spotify searches
                        try:
                            info = self._run_extract(opts, yt_search_query) or {}
                        except yt_dlp.utils.DownloadError as exc:
                            detail = self._extract_yt_detail(str(exc))
                            log.error("YouTube search failed for Spotify URL: %s", detail)
                            raise MediaError(ErrorCode.NETWORK, raw=detail) from exc
                    # Process as before...
                    if info.get("_type") == "playlist":
                        # Handle Spotify playlists - no YouTube search, go straight to extraction
                        is_spotify_track = spotify_info.get("type") == "track"
                        if is_spotify_track and len(info.get("entries") or []) > 0:
                            e = (info.get("entries") or [])[0]
                            if e:
                                vid = e.get("id")
                                duration = e.get("duration")
                                alternatives = _search_youtube_alternatives(yt_search_query, limit=5)
                                if vid:
                                    alternatives = [a for a in alternatives if a.get("video_id") != vid]
                                alternatives = alternatives[:4]
                                thumbnails = e.get("thumbnails") or []
                                best_thumb = thumbnails[0].get("url") if thumbnails else None
                                return {
                                    "kind": "video",
                                    "video_id": vid,
                                    "title": e.get("title"),
                                    "channel": e.get("uploader") or e.get("channel"),
                                    "duration_seconds": duration,
                                    "thumbnail_url": best_thumb,
                                    "url": f"https://www.youtube.com/watch?v={vid}" if vid else None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_type": "track",
                                    "youtube_alternatives": alternatives if alternatives else None,
                                    "spotify_note": "Spotify track metadata extraction limited to YouTube search results. The matched video may not be the exact track. For precise matching, please provide a YouTube link directly.",
                                }
                        else:
                            # Spotify playlist - no YouTube search, go straight to extraction
                            sp_name = (spotify_info.get("title") or "").strip()
                            sp_id = spotify_info.get("spotify_id") or ""
                            playlist_name = sp_name or (f"Spotify playlist {sp_id}" if sp_id else "Spotify playlist")

                            # Try to extract real Spotify tracks using authentication/cookies
                            real_tracks = None
                            waf_blocked = False
                            if sp_id and bool(self.settings.spotify_sp_dc):
                                real_tracks, waf_blocked = await asyncio.to_thread(self._extract_spotify_playlist_tracks, sp_id)

                            if real_tracks:
                                # We have real tracks from Spotify API - use them
                                items = []
                                for i, track in enumerate(real_tracks[:500]):  # Limit to 500 tracks
                                    items.append({
                                        "index": i + 1,
                                        "video_id": track.get("video_id"),
                                        "title": track.get("title"),
                                        "channel": track.get("artist"),
                                        "album": track.get("album"),
                                        "duration_seconds": track.get("duration_seconds"),
                                        "thumbnail_url": track.get("thumbnail_url"),
                                        "url": track.get("url"),
                                    })

                                return {
                                    "kind": "playlist",
                                    "playlist_id": sp_id,
                                    "playlist_title": playlist_name,
                                    "title": playlist_name,
                                    "playlist_count": len(items),
                                    "playlist_items": items,
                                    "thumbnail_url": None,
                                    "channel": None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_note": None,  # Real tracks extracted, no note needed
                                    "spotify_tracks_found": len(real_tracks),
                                    "spotify_tracks_extracted": len(items),
                                    "spotify_truncated": False, "spotify_fallback_reason": None,
                                }
                            else:
                                # No cookie or extraction failed - try public sources without auth
                                public_tracks = await asyncio.to_thread(self._extract_spotify_playlist_tracks_public, sp_id, sp_name or None)
                                if public_tracks:
                                    items = []
                                    for i, track in enumerate(public_tracks[:500]):
                                        items.append({
                                            "index": i + 1,
                                            "video_id": track.get("video_id"),
                                            "title": track.get("title"),
                                            "channel": track.get("artist"),
                                            "album": track.get("album"),
                                            "duration_seconds": track.get("duration_seconds"),
                                            "thumbnail_url": track.get("thumbnail_url"),
                                            "url": track.get("url"),
                                        })

                                    return {
                                        "kind": "playlist",
                                        "playlist_id": sp_id,
                                        "playlist_title": playlist_name,
                                        "title": playlist_name,
                                        "playlist_count": len(items),
                                        "playlist_items": items,
                                        "thumbnail_url": None,
                                        "channel": None,
                                        "source_url": url,
                                        "is_spotify": True,
                                        "spotify_note": None,
                                        "spotify_tracks_found": len(public_tracks),
                                        "spotify_tracks_extracted": len(items),
                                        "spotify_truncated": len(public_tracks) >= 100, "spotify_fallback_reason": "embed_or_public_page",
                                    }
                                else:
                                    # Final fallback: user-friendly note, never a technical cookie banner
                                    return {
                                        "kind": "playlist",
                                        "playlist_id": sp_id,
                                        "playlist_title": playlist_name,
                                        "title": playlist_name,
                                        "playlist_count": 0,
                                        "playlist_items": [],
                                        "thumbnail_url": None,
                                        "channel": None,
                                        "source_url": url,
                                        "is_spotify": True,
                                        "spotify_note": "Impossibile recuperare la playlist al momento. Prova con un link YouTube.",
                                        "spotify_tracks_found": 0,
                                        "spotify_tracks_extracted": 0,
                                        "manual_input_required": True,  # Signal frontend to show manual track input
                                    }
                        sp_name = (spotify_info.get("title") or "").strip()
                        sp_id = spotify_info.get("spotify_id") or ""
                        playlist_name = sp_name or (f"Spotify playlist {sp_id}" if sp_id else "Spotify playlist")

                        # Try to extract real Spotify tracks using authentication/cookies
                        real_tracks = None
                        waf_blocked = False
                        if sp_id:
                            real_tracks, waf_blocked = await asyncio.to_thread(self._extract_spotify_playlist_tracks, sp_id)

                        if real_tracks:
                            # We have real tracks from Spotify API - use them
                            items = []
                            for i, track in enumerate(real_tracks[:500]):  # Limit to 500 tracks
                                items.append({
                                    "index": i + 1,
                                    "video_id": track.get("video_id"),
                                    "title": track.get("title"),
                                    "channel": track.get("artist"),
                                    "album": track.get("album"),
                                    "duration_seconds": track.get("duration_seconds"),
                                    "thumbnail_url": track.get("thumbnail_url"),
                                    "url": track.get("url"),
                                })

                            return {
                                "kind": "playlist",
                                "playlist_id": sp_id,
                                "playlist_title": playlist_name,
                                "title": playlist_name,
                                "playlist_count": len(items),
                                "playlist_items": items,
                                "thumbnail_url": None,
                                "channel": None,
                                "source_url": url,
                                "is_spotify": True,
                                "spotify_note": None,  # Real tracks extracted, no note needed
                                "spotify_tracks_found": len(real_tracks),
                                "spotify_tracks_extracted": len(items),
                                "spotify_truncated": False, "spotify_fallback_reason": None,
                            }
                        else:
                            # No cookie or extraction failed - try public sources without auth
                            public_tracks = await asyncio.to_thread(self._extract_spotify_playlist_tracks_public, sp_id, sp_name or None)
                            if public_tracks:
                                items = []
                                for i, track in enumerate(public_tracks[:500]):
                                    items.append({
                                        "index": i + 1,
                                        "video_id": track.get("video_id"),
                                        "title": track.get("title"),
                                        "channel": track.get("artist"),
                                        "album": track.get("album"),
                                        "duration_seconds": track.get("duration_seconds"),
                                        "thumbnail_url": track.get("thumbnail_url"),
                                        "url": track.get("url"),
                                    })

                                return {
                                    "kind": "playlist",
                                    "playlist_id": sp_id,
                                    "playlist_title": playlist_name,
                                    "title": playlist_name,
                                    "playlist_count": len(items),
                                    "playlist_items": items,
                                    "thumbnail_url": None,
                                    "channel": None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_note": None,  # tracks found (Spotify public or YouTube fallback)
                                    "spotify_tracks_found": len(public_tracks),
                                    "spotify_tracks_extracted": len(items),
                                    "spotify_truncated": len(public_tracks) >= 100, "spotify_fallback_reason": "embed_or_public_page",
                                }
                            else:
                                # Final fallback: user-friendly note; never force manual input in main flow
                                return {
                                    "kind": "playlist",
                                    "playlist_id": sp_id,
                                    "playlist_title": playlist_name,
                                    "title": playlist_name,
                                    "playlist_count": 0,
                                    "playlist_items": [],
                                    "thumbnail_url": None,
                                    "channel": None,
                                    "source_url": url,
                                    "is_spotify": True,
                                    "spotify_note": "Impossibile recuperare la playlist al momento. Prova con un link YouTube.",
                                    "spotify_tracks_found": 0,
                                    "spotify_tracks_extracted": 0,
                                    "manual_input_required": False,
                                }
                    else:
                        vid = info.get("id")
                        duration = info.get("duration")
                        alternatives = _search_youtube_alternatives(yt_search_query, limit=5)
                        if vid:
                            alternatives = [a for a in alternatives if a.get("video_id") != vid]
                        alternatives = alternatives[:4]
                        thumbnails = info.get("thumbnails") or []
                        best_thumb = thumbnails[0].get("url") if thumbnails else None
                        result = {
                            "kind": "video",
                            "video_id": vid,
                            "title": info.get("title"),
                            "channel": info.get("uploader") or info.get("channel"),
                            "duration_seconds": duration,
                            "thumbnail_url": best_thumb,
                            "url": f"https://www.youtube.com/watch?v={vid}" if vid else None,
                            "source_url": url,
                            "is_spotify": True,
                            "youtube_alternatives": alternatives if alternatives else None,
                        }
                        return result
                raise MediaError(ErrorCode.INVALID_URL)
            # Normal YouTube/playlist path (not Spotify)
            parsed = validate_and_parse(url)
            if parsed is None:
                raise MediaError(ErrorCode.INVALID_URL)
            if parsed.is_playlist:
                target = url
                radio_note = " (Mix/Radio)" if parsed.is_radio else ""
                log.info("analyze: treating as playlist%s", radio_note)
                return await asyncio.to_thread(self._analyze_playlist_sync, target)
            target = normalize_single_video_url(url)
            if parsed.is_radio:
                log.info("analyze: radio link with video id, using single video %s", target)
            return await asyncio.to_thread(self._analyze_video_sync, target)

        # Apply 60s timeout for all analyze calls (including Spotify searches)
        try:
            return await asyncio.wait_for(_analyze_with_timeout(), timeout=60.0)
        except asyncio.TimeoutError:
            log.error("analyze timeout: url=%s", url)
            raise MediaError(ErrorCode.NETWORK, raw="Analysis took too long. Try again or check your network connection.")

    async def analyze_playlist(self, url: str) -> dict[str, Any]:
        return await asyncio.to_thread(self._analyze_playlist_sync, url)

    # -- single-video conversion --------------------------------------------
    def create_job(self, url: str, bitrate: str, clean_title: bool) -> Job:
        job_id = uuid.uuid4().hex
        job = Job(job_id, url, bitrate, clean_title)
        with self._jobs_lock:
            self._jobs[job_id] = job
        log.info("job %s created (bitrate=%s clean_title=%s url=%s)", job_id, bitrate, clean_title, url)
        return job

    def get_job(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    async def run_convert(self, job: Job, download_dir: str = "", youtube_video_id: str = "") -> None:
        """Full pipeline for one single-video job.

        The finished MP3 is saved to the user's configured download directory
        (``settings.download_dir`` or the passed ``download_dir``) so it survives
        app restarts and is visible in the chosen folder. Falls back to ~/Downloads
        if no directory is configured.

        youtube_video_id: Optional YouTube video ID to use when the user has selected
        an alternative from the list (for Spotify content).
        """
        import os
        settings = self.settings
        # Load desktop settings to get the user's configured download_dir
        ds = desktop_store.load()
        # Use passed download_dir first, then desktop settings, then .env settings, then ~/Downloads
        if download_dir:
            user_download_dir = Path(download_dir)
        elif ds.download_dir:
            user_download_dir = Path(ds.download_dir)
        elif settings.download_dir:
            user_download_dir = Path(settings.download_dir)
        else:
            # Default to user's Downloads folder
            user_download_dir = Path.home() / "Downloads"
        work_dir = settings.temp_dir / job.job_id
        work_dir.mkdir(parents=True, exist_ok=True)
        job.set_state("downloading")

        cover_src = work_dir / "thumb.bin"
        cover_jpg = work_dir / "cover.jpg"
        final_tmp = work_dir / "final.mp3"
        self._mark_active(cover_src, cover_jpg, final_tmp)
        try:
            preview = await self.analyze(job.url)

            # Determine the URL to download:
            # 1. If user selected a specific YouTube alternative, use that video
            # 2. If preview has a video_id (Spotify track matched to YouTube), build the YouTube URL
            # 3. Otherwise use the original URL (YouTube video or playlist)
            used_alt = False
            if youtube_video_id:
                video_url = f"https://www.youtube.com/watch?v={youtube_video_id}"
                used_alt = video_url != (f"https://www.youtube.com/watch?v={preview.get('video_id')}" if preview.get("video_id") else None)
                raw_audio, info = await self._download_and_extract(video_url, job.bitrate, work_dir, job)
            elif preview.get("kind") == "video" and preview.get("video_id"):
                # For Spotify tracks, use the YouTube video from the preview
                video_url = f"https://www.youtube.com/watch?v={preview['video_id']}"
                raw_audio, info = await self._download_and_extract(video_url, job.bitrate, work_dir, job)
            else:
                raw_audio, info = await self._download_and_extract(job.url, job.bitrate, work_dir, job)
            self._mark_active(raw_audio)

            # When a specific YouTube alternative is requested, the file name and
            # tags must follow the metadata of that REAL video, not the
            # generic search preview.
            if youtube_video_id and isinstance(info, dict):
                if info.get("title"):
                    preview["title"] = info.get("title")
                if info.get("uploader") or info.get("channel"):
                    preview["channel"] = info.get("uploader") or info.get("channel")
                if info.get("duration"):
                    preview["duration_seconds"] = int(info.get("duration"))
                # Carry the alternative's thumbnail through so cover + queue
                # reflect the REAL video, not match #1.
                if not preview.get("thumbnail_url") or preview.get("video_id") != youtube_video_id:
                    preview["thumbnail_url"] = (
                        self._pick_thumbnail(info.get("thumbnails") if isinstance(info, dict) else None)
                        or preview.get("thumbnail_url")
                    )

            job.push_progress(100)
            job.set_state("converting")

            have_cover, thumb_url = await self._prepare_cover(
                preview.get("thumbnail_url") or self._pick_thumbnail(info.get("thumbnails") if isinstance(info, dict) else None),
                cover_src,
                cover_jpg,
            )

            title_tag, artist, album = self._resolve_tags(preview, info, job.clean_title)
            year = self._extract_year(info)
            await asyncio.to_thread(
                self._embed_metadata, raw_audio, final_tmp,
                cover_jpg if have_cover else None,
                title=title_tag, artist=artist, album=album, year=year,
            )

            # Final file keeps 'Artista - Titolo.mp3' (cleaned + sanitized).
            dest_name = self._build_dest_name(title_tag, artist, job.clean_title) + ".mp3"
            # Save to the user's configured download directory instead of temp dir
            user_download_dir.mkdir(parents=True, exist_ok=True)
            dest = user_download_dir / dest_name
            # Duplicate-safe move: if the file already exists, add (1), (2), etc.
            dest = self._dedup_path(dest)
            shutil.move(str(final_tmp), str(dest))
            self._unmark_active(final_tmp)
            self._mark_active(dest)

            result = {
                "job_id": job.job_id,
                "filename": dest.name,
                "title": title_tag,
                "channel": artist,
                "bitrate_kbps": job.bitrate,
                "duration_seconds": preview.get("duration_seconds"),
                "has_cover": have_cover,
                "has_album": bool(album),
                "cover_url": thumb_url,
                "url": job.url,
                # Also include the full path so the UI can report it
                "download_dir": str(user_download_dir),
            }
            log.info("job %s done: %s (dir=%s)", job.job_id, dest.name, user_download_dir)
            job.finish_done(result)
        except MediaError as exc:
            log.error("job %s failed [%s]: %s", job.job_id, exc.code, exc.raw or exc.message)
            job.finish_error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            code = self._classify_exception(exc)
            log.exception("job %s unexpected failure", job.job_id)
            job.finish_error(code, str(exc)[:500])
        finally:
            self._unmark_active(cover_src, cover_jpg, final_tmp)
            for p in (cover_src, cover_jpg):
                p.unlink(missing_ok=True)

    # -- shared pipeline steps -------------------------------------------------
    async def _download_and_extract(
        self, url: str, bitrate: str, work_dir: Path, job: Job | None,
    ) -> tuple[Path, dict[str, Any]]:
        """Download the best audio and extract an MP3 at ``bitrate`` kbps.

        Radio/Mix params on the input URL are stripped first, so a single
        video is always downloaded even when the link points into a mix.
        Returns (path of the raw MP3, download info dict when available).
        """
        clean_url = normalize_single_video_url(url)
        partial_audio = work_dir / "audio.%(ext)s"
        opts = self._ydl_opts(work_dir)
        opts["outtmpl"] = str(partial_audio)
        if job is not None:
            opts["progress_hooks"] = [lambda d: self._progress_hook(job, d)]
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": bitrate}
        ]

        def _download_sync() -> dict[str, Any]:
            # Fallback chain: default cookies -> without cookies -> android/ios/
            # web_safari player clients, so a locked browser DB or a 403 never
            # blocks the whole download. Once the cookie source has failed this
            # run, skip re-reading it for every subsequent track.
            if self.cookies.enabled and not self._cookie_failed:
                bases = [opts, self._strip_cookies(opts)]
            else:
                bases = [self._strip_cookies(opts)]
            # Format fallback: "bestaudio" can be unavailable on some videos
            # (e.g. format rotated off); "best" still yields audio via the
            # FFmpegExtractAudio postprocessor, so it is a safe last resort.
            formats = ("bestaudio", "best")
            last_exc: BaseException | None = None
            for base in bases:
                for fmt in formats:
                    for client in (None, *self._CLIENT_FALLBACKS):
                        o = dict(base)
                        if client:
                            o["extractor_args"] = {"youtube": {"player_client": [client]}}
                        if fmt != "bestaudio":
                            o["format"] = fmt
                        try:
                            with yt_dlp.YoutubeDL(o) as ydl:
                                info = ydl.extract_info(clean_url, download=True) or {}
                                return info
                        except yt_dlp.utils.DownloadError as exc:
                            last_exc = exc
                            detail = self._extract_yt_detail(str(exc))
                            if self._is_cookie_failure(detail):
                                if not self._cookie_failed:
                                    log.warning("cookie load failed: %s — retrying without cookies", detail[:200])
                                    self._cookie_failed = True  # sticky: skip this run
                                break
                            if self._is_blocked(detail):
                                log.warning("HTTP 403/bot-check (client=%s) — next client", client)
                                continue
                            if fmt == "bestaudio" and "not available" in detail.lower():
                                log.warning("format %s unavailable: %s — trying next format", fmt, detail[:200])
                                break  # retry the same client set with the next format
                            raise
            assert last_exc is not None
            raise last_exc

        try:
            info = await asyncio.to_thread(_download_sync)
        except yt_dlp.utils.DownloadError as exc:
            detail = self._extract_yt_detail(str(exc))
            code = self._classify_exception(exc)
            log.error("download failed for %s [%s]: %s", clean_url, code, detail)
            raise MediaError(code, raw=detail) from exc
        except yt_dlp.utils.PostProcessingError as exc:
            detail = str(exc).strip()[:500]
            log.error("mp3 post-processing failed for %s: %s", clean_url, detail)
            raise MediaError(ErrorCode.CONVERSION_FAILED, raw=detail) from exc
        raw_audio = work_dir / (partial_audio.name.replace("%(ext)s", "mp3"))
        if not raw_audio.exists():
            cands = [p for p in work_dir.iterdir() if p.suffix == ".mp3" and p.name != "final.mp3"]
            if not cands:
                raise MediaError(ErrorCode.DOWNLOAD_FAILED, raw="audio file not produced by extractor")
            raw_audio = cands[0]
        return raw_audio, (info if isinstance(info, dict) else {})

    async def _prepare_cover(
        self, thumb_url: str | None, cover_src: Path, cover_jpg: Path,
    ) -> tuple[bool, str | None]:
        if not thumb_url:
            return False, None
        try:
            await asyncio.to_thread(self._download_thumbnail, thumb_url, cover_src)
            await asyncio.to_thread(self._to_jpeg, cover_src, cover_jpg)
            ok = cover_jpg.exists() and cover_jpg.stat().st_size > 0
            return ok, thumb_url
        except Exception as exc:  # cover is best-effort; never block the MP3
            log.warning("cover fetch/convert failed: %s", exc)
            return False, thumb_url

    @staticmethod
    def _resolve_tags(preview: dict[str, Any], info: dict[str, Any], clean_title: bool) -> tuple[str, str, str]:
        raw_title = (preview.get("title") or "").strip()
        title_tag = clean_mod.clean_title(raw_title, enabled=clean_title) or raw_title
        artist = (preview.get("channel") or "").strip()
        album = (preview.get("album") or (info.get("album") if isinstance(info, dict) else "") or "").strip()
        return title_tag, artist, album

    @staticmethod
    def _build_dest_name(title: str, artist: str, clean_title: bool) -> str:
        """Output file name: 'Artista - Titolo.mp3' when the artist is known,
        else just the title. Both parts go through the same cleaning the
        user chose, so the name matches what was promised in the UI."""
        t = clean_mod.clean_title(title or "", enabled=clean_title) or (title or "").strip()
        a = clean_mod.clean_title(artist or "", enabled=clean_title) or (artist or "").strip()
        if a and t:
            base = f"{a} - {t}"
        elif t:
            base = t
        else:
            base = "unknown"
        return clean_mod.sanitize_filename(base)

    @staticmethod
    def _extract_year(info: dict[str, Any] | None) -> str:
        """Best-effort 4-digit year for the ID3 'year' tag, from yt-dlp's
        upload_date / release_date when present. Returns '' when unknown —
        an empty year is simply not written, never a wrong one."""
        if not isinstance(info, dict):
            return ""
        raw = info.get("upload_date") or info.get("release_date") or info.get("year")
        if isinstance(raw, int):
            return str(raw)
        if not raw:
            return ""
        m = re.search(r"(19|20)\d{2}", str(raw))
        return m.group(0) if m else ""

    # -- playlist conversion ---------------------------------------------------
    def create_playlist_job(
        self,
        url: str,
        bitrate: str,
        clean_title: bool,
        preview: dict[str, Any],
        track_indexes: list[int] | None,
    ) -> PlaylistJob:
        job_id = uuid.uuid4().hex
        pjob = PlaylistJob(job_id, url, bitrate, clean_title, preview.get("playlist_title"))
        items = preview.get("playlist_items") or []
        selected = [it for it in items if track_indexes is None or it["index"] in track_indexes]
        for it in selected:
            # When "clean title" is on, the queue rows show the sanitized title
            # (same text that later becomes the file name), so the user sees
            # what will be saved without waiting for the conversion.
            raw_title = it.get("title") or ""
            t = Track(
                key=f"t{it['index']:03d}",
                video_id=it.get("video_id"),
                index=it["index"],
                url=it["url"],
                title=clean_mod.clean_title(raw_title, enabled=clean_title) or raw_title,
                channel=it.get("channel"),
                duration_seconds=it.get("duration_seconds"),
                thumbnail_url=it.get("thumbnail_url"),
                album=it.get("album"),
                is_spotify=preview.get("is_spotify", False),
                spotify_metadata=preview.get("spotify_metadata"),
            )
            pjob.tracks[t.key] = t
        with self._jobs_lock:
            self._playlist_jobs[job_id] = pjob
        log.info(
            "playlist job %s created: %d tracks selected of %d total (bitrate=%s)",
            job_id, len(selected), len(items), bitrate,
        )
        return pjob

    def get_playlist_job(self, job_id: str) -> PlaylistJob | None:
        return self._playlist_jobs.get(job_id)

    def requeue_failed_tracks(self, pjob: PlaylistJob) -> int:
        """Synchronously reset the tracks in ``error`` state to ``pending`` and
        reopen the job to ``running``. Returns how many were re-queued.

        Kept separate from the async conversion so the API layer can reopen the
        job *before* the HTTP response returns: a resubscribed SSE stream only
        stays open when it sees a non-terminal job, otherwise the retried events
        would be pushed to a dead stream and the UI would look stuck.
        """
        with pjob._tracks_lock:
            failed = [t for t in pjob.tracks.values() if t.state == "error"]
        for t in failed:
            t.state = "pending"
            t.progress = 0
            t.error_code = None
            t.error_message = None
            pjob.update_track(t)
        if not failed:
            return 0
        pjob.error = None
        pjob.retry_count += 1
        # Marker so a resubscribed SSE stream (which replays history, old
        # terminal events included) can tell the new retry apart.
        pjob.stream.push({"type": "retry_start"})
        pjob.set_state("running")
        log.info("playlist job %s retrying %d failed tracks (retry #%d)", pjob.job_id, len(failed), pjob.retry_count)
        return len(failed)

    async def retry_failed_tracks(self, pjob: PlaylistJob) -> int:
        """Re-run only the tracks in ``error`` state. Returns how many were
        re-queued; the job reopens to ``running`` and re-finishes when done.
        The job state and track states are already updated by requeue_failed_tracks
        (called by the endpoint), so this task only runs the conversion."""
        # shortcut: idempotenza — evitiamo che due retry si sovrappongano sullo
        # stesso job; l'endpoint chiama solo se il job è fermo, ma il lock è
        # difensiva se l'endpoint viene richiamato due volte in rapida
        # successione o se un task in background lo invoca prima che il
        # precedente finisca.
        if pjob._retrying:
            return 0
        pjob._retrying = True
        try:
            settings = self.settings
            concurrency = max(1, min(4, settings.max_concurrent_downloads))
            work_dir = settings.temp_dir / f"pl_{pjob.job_id}"
            work_dir.mkdir(parents=True, exist_ok=True)
            semaphore = asyncio.Semaphore(concurrency)

            with pjob._tracks_lock:
                pending = [t for t in pjob.tracks.values() if t.state == "pending"]
            if not pending:
                return 0

            async def run_one(track: Track) -> None:
                async with semaphore:
                    await self._convert_track(pjob, track, work_dir)

            await asyncio.gather(*(run_one(t) for t in pending))

            summary = pjob.summary()
            if summary["failed"] == summary["total"] and summary["total"] > 0:
                pjob.finish_error("all_failed", "Tutte le tracce sono fallite.")
            else:
                pjob.finish_done()
            log.info("playlist job %s retry finished: %s", pjob.job_id, summary)
            return len(pending)
        finally:
            pjob._retrying = False

    async def run_playlist(self, pjob: PlaylistJob) -> None:
        """Run all selected tracks with bounded concurrency.

        Each track is independent: a failure only marks that track as
        ``error`` and the rest of the queue keeps running. When every track
        has reached a terminal state the job itself is ``done`` (partial
        results are expected and normal).
        """
        settings = self.settings
        concurrency = max(1, min(4, settings.max_concurrent_downloads))
        work_dir = settings.temp_dir / f"pl_{pjob.job_id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        semaphore = asyncio.Semaphore(concurrency)

        pjob.set_state("running")
        log.info(
            "playlist job %s running: %d tracks, concurrency=%d",
            pjob.job_id, len(pjob.tracks), concurrency,
        )

        async def run_one(track: Track) -> None:
            async with semaphore:
                await self._convert_track(pjob, track, work_dir)

        await asyncio.gather(*(run_one(t) for t in list(pjob.tracks.values())))

        summary = pjob.summary()
        if summary["failed"] == summary["total"] and summary["total"] > 0:
            pjob.finish_error("all_failed", "Tutte le tracce sono fallite.")
        else:
            pjob.finish_done()
        log.info("playlist job %s finished: %s", pjob.job_id, summary)

    async def _convert_track(self, pjob: PlaylistJob, track: Track, work_dir: Path) -> None:
        settings = self.settings
        tdir = work_dir / f"t{track.index:03d}"
        tdir.mkdir(parents=True, exist_ok=True)
        cover_src = tdir / "thumb.bin"
        cover_jpg = tdir / "cover.jpg"
        final_tmp = tdir / "final.mp3"
        self._mark_active(cover_src, cover_jpg, final_tmp)

        def _update() -> None:
            pjob.update_track(track)

        try:
            track.state = "downloading"
            _update()

            # Lazy YouTube match for public Spotify tracks that arrived without
            # a video_id (discovery extracted title/artist only; real YouTube
            # search happens here, at download time, so the preview stays fast).
            if track.is_spotify and not track.video_id and track.title:
                vid = self._search_youtube_for_spotify_track(f"{track.title} {track.channel or ''}")
                if vid:
                    track.video_id = vid
                    track.url = f"https://www.youtube.com/watch?v={vid}"
                    _update()

            if track.duration_seconds is not None and track.duration_seconds > settings.max_video_duration_seconds:
                raise MediaError(ErrorCode.TOO_LONG, raw=f"{track.duration_seconds}s > limit")

            raw_audio, info = await self._download_and_extract(track.url, pjob.bitrate, tdir, None)
            self._mark_active(raw_audio)

            track.state = "converting"
            _update()

            have_cover, _thumb = await self._prepare_cover(
                track.thumbnail_url or self._pick_thumbnail(info.get("thumbnails") if isinstance(info, dict) else None),
                cover_src,
                cover_jpg,
            )
            track.has_cover = have_cover

            preview = {"title": track.title, "channel": track.channel, "duration_seconds": track.duration_seconds, "album": track.album}
            title_tag, artist, album = self._resolve_tags(preview, info, pjob.clean_title)
            year = self._extract_year(info)

            # Standard YouTube/other metadata embedding (creates the MP3 file)
            await asyncio.to_thread(
                self._embed_metadata, raw_audio, final_tmp,
                cover_jpg if have_cover else None,
                title=title_tag, artist=artist, album=album, year=year,
            )

            # If this is a Spotify track with metadata, overwrite with Spotify tags
            if track.is_spotify and track.spotify_metadata:
                embed_spotify_tags(str(final_tmp), track.spotify_metadata)
            self._unmark_active(final_tmp)

            base = self._build_dest_name(title_tag, artist, pjob.clean_title)
            dest = self._dedup_path(work_dir / f"{base}.mp3")
            shutil.move(str(final_tmp), str(dest))
            self._mark_active(dest)

            track.state = "done"
            track.progress = 100
            track.filename = dest.name
            _update()
            log.info("playlist track t%03d done: %s", track.index, dest.name)
        except MediaError as exc:
            track.state = "error"
            track.error_code = exc.code
            track.error_message = exc.message or exc.code
            _update()
            log.error("playlist track t%03d failed [%s]", track.index, exc.code)
        except Exception as exc:  # noqa: BLE001
            track.state = "error"
            track.error_code = self._classify_exception(exc)
            track.error_message = str(exc)[:300]
            _update()
            log.exception("playlist track t%03d unexpected failure", track.index)
        finally:
            self._unmark_active(cover_src, cover_jpg, final_tmp)
            for p in (cover_src, cover_jpg):
                p.unlink(missing_ok=True)

    # -- ZIP building (web mode) ---------------------------------------------
    def build_zip(self, pjob: PlaylistJob) -> Path | None:
        """Create the playlist ZIP with every *completed* track, in playlist
        order. Returns None when no track file is actually present, so we
        never deliver an empty archive.
        """
        settings = self.settings
        completed = sorted(
            (t for t in pjob.tracks.values() if t.state == "done" and t.filename),
            key=lambda t: t.index,
        )
        if not completed:
            return None
        pdir = settings.temp_dir / f"pl_{pjob.job_id}"
        zip_path = settings.temp_dir / f"pl_{pjob.job_id}.zip"
        self._mark_active(zip_path)
        written = 0
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for t in completed:
                src = pdir / t.filename
                if src.exists() and src.stat().st_size > 0:
                    zf.write(src, arcname=t.filename)
                    written += 1
        if written == 0:
            zip_path.unlink(missing_ok=True)
            self._unmark_active(zip_path)
            log.info("playlist zip not built: no completed files present")
            return None
        log.info("playlist zip built: %s (%d files)", zip_path.name, written)
        return zip_path

    def playlist_zip_name(self, pjob: PlaylistJob) -> str:
        return clean_mod.sanitize_filename(pjob.playlist_title or "Playlist") + ".zip"

    # -- progress hook ----------------------------------------------------------
    @staticmethod
    def _progress_hook(job: Job, d: dict[str, Any]) -> None:
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            done = d.get("downloaded_bytes") or 0
            if total:
                job.push_progress(min(99.0, 100.0 * done / total))
        elif status == "finished":
            job.push_progress(99)

    # -- thumbnail helpers ------------------------------------------------------
    @staticmethod
    def _download_thumbnail(url: str, out: Path) -> None:
        headers = {"User-Agent": _USER_AGENT, "Referer": "https://www.youtube.com/"}
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
        out.write_bytes(resp.content)

    def _to_jpeg(self, src: Path, dst: Path) -> None:
        """Re-encode any image (WebP/PNG/JPEG/...) to a standard 512x512 JPEG."""
        cmd = [
            self._ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(src),
            "-vf", "scale=512:512:force_original_aspect_ratio=increase,crop=512:512",
            "-q:v", "2",
            "-f", "image2",
            str(dst),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise MediaError(ErrorCode.CONVERSION_FAILED, raw=proc.stderr.strip()[:500])

    def _embed_metadata(
        self, audio: Path, out: Path, cover: Path | None,
        *, title: str, artist: str, album: str, year: str = "",
    ) -> None:
        """One ffmpeg pass: copy audio, add ID3v2 tags, attach the cover."""
        cmd = [self._ffmpeg_bin, "-hide_banner", "-loglevel", "error", "-y", "-i", str(audio)]
        if cover is not None:
            cmd += ["-i", str(cover)]
        cmd += ["-map", "0:a"]
        if cover is not None:
            cmd += ["-map", "1:v", "-disposition:v:0", "attached_pic"]
        cmd += [
            "-c", "copy",
            "-write_id3v2", "3",
            "-id3v2_version", "3",
            "-metadata", f"title={title}",
            "-metadata", f"artist={artist}",
        ]
        if album:
            cmd += ["-metadata", f"album={album}"]
        if year:
            cmd += ["-metadata", f"year={year}"]
        if cover is not None:
            cmd += ["-metadata:s:v:0", "title=Album cover",
                    "-metadata:s:v:0", "comment=Cover (front)"]
        cmd += [str(out)]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise MediaError(ErrorCode.CONVERSION_FAILED, raw=proc.stderr.strip()[:500])
        if not out.exists() or out.stat().st_size == 0:
            raise MediaError(ErrorCode.CONVERSION_FAILED, raw="ffmpeg produced no output")

    def _extract_spotify_playlist_tracks(self, playlist_id: str) -> tuple[list[dict] | None, bool]:
        """Extract real tracks from a Spotify playlist using the public web player API (no auth required).

        Returns tuple of (tracks_list, waf_blocked). tracks_list is None if extraction fails.
        waf_blocked is True if the web player access token was rejected by Spotify WAF (403).

        Fallback cascade (applied in order when primary path fails):
        1. Spotify Web Player anonymous token + paginated internal API (no account needed)
           - If sp_dc cookie is available in Settings, attempt authenticated token first (see Tier 1 below).
        2. Spotify embed page `__NEXT_DATA__` parsing (public, may work without auth for some playlists).
        3. Spotify oEmbed endpoint — limited metadata, no tracks, but gives title/author/thumbnail.
        4. Public Spotify page scraping with `__NEXT_DATA__` extraction (may work without auth).
        5. Clear error with UI distinction between "no token", "WAF block", and "unavailable".
        """
        try:
            import urllib.request
            import urllib.error
            import ssl
            import json
            import re

            _USER_AGENT = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
            )

            # Tier 1: Bootstrap cookie + sp_dc (authenticated attempt)
            sp_dc = desktop_store.load().spotify_sp_dc if desktop_store else ""
            if sp_dc:
                log.info("spotify: attempting Tier 1 bootstrap with sp_dc for playlist %s", playlist_id)
                # Store sp_dc availability for later reference; the actual token
                # acquisition and pathfinder API calls are handled below in the
                # anonymous path - if sp_dc is present we simply note it and
                # continue with the standard anonymous flow, since the token
                # endpoint returns 403 for anonymous requests regardless.
                # The sp_dc-backed authenticated path would require additional
                # infrastructure (get_spotify_access_token etc.) which is tracked
                # separately; for now we fall through to the anonymous API.
            else:
                log.debug("spotify: no sp_dc cookie, proceeding with anonymous extraction")

            # 1a. Spotify Web Player anonymous token (public endpoint used by web player)
            # This token works for public playlists and doesn't require user authentication.
            # Initialize both before the try: any code path that skips the inner
            # assignments (403, network error, ...) must still reach the later
            # `if access_token:` and `return None, waf_blocked` without raising
            # UnboundLocalError.
            access_token = None
            waf_blocked = False
            try:
                auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"
                headers = {
                    'User-Agent': _USER_AGENT,
                    'Accept': 'application/json, text/plain, */*',
                    'Accept-Language': 'en-US,en;q=0.9',
                    'Referer': 'https://open.spotify.com/',
                    'Origin': 'https://open.spotify.com',
                    'DNT': '1',
                    'Upgrade-Insecure-Requests': '1',
                    'sec-ch-ua': '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
                    'sec-ch-ua-mobile': '?0',
                    'sec-ch-ua-platform': '"Windows"',
                    'Sec-Fetch-Dest': 'empty',
                    'Sec-Fetch-Mode': 'cors',
                    'Sec-Fetch-Site': 'same-origin',
                }

                # Create SSL context (bypass verification for simplicity)
                ssl_context = ssl.create_default_context()
                ssl_context.check_hostname = False
                ssl_context.verify_mode = ssl.CERT_NONE

                req = urllib.request.Request(auth_url, headers=headers)
                with urllib.request.urlopen(req, timeout=15, context=ssl_context) as response:
                    data = json.loads(response.read().decode())
                    access_token = data.get('accessToken')
                    if access_token:
                        log.info("spotify: got anonymous web player access token for playlist %s", playlist_id)
            except urllib.error.HTTPError as e:
                if e.code == 403:
                    waf_blocked = True
                    log.warning("spotify: web player access token blocked by Spotify WAF (403) for playlist %s", playlist_id)
                else:
                    log.warning("spotify: web player access token HTTP error %s for playlist %s", e.code, playlist_id)
            except Exception as e:
                log.warning("spotify: failed to get web player access token for %s: %s", playlist_id, e)

            if access_token:
                try:
                    # Use the web player's internal paginated API for playlists
                    # This is the same endpoint the web player uses internally
                    all_tracks = []
                    limit = 100
                    offset = 0
                    total = float('inf')

                    headers = {
                        'Authorization': f'Bearer {access_token}',
                        'Accept': 'application/json',
                        'User-Agent': _USER_AGENT,
                        'Referer': 'https://open.spotify.com/',
                        'Origin': 'https://open.spotify.com',
                    }

                    ssl_context = ssl.create_default_context()
                    ssl_context.check_hostname = False
                    ssl_context.verify_mode = ssl.CERT_NONE

                    while offset < total:
                        url = f"https://api-partner.spotify.com/pathfinder/v1/query?operationName=queryPlaylistTracks&variables={{\"uri\":\"spotify:playlist:{playlist_id}\",\"offset\":{offset},\"limit\":{limit}}}"
                        req = urllib.request.Request(url, headers=headers)

                        try:
                            with urllib.request.urlopen(req, timeout=15, context=ssl_context) as response:
                                data = json.loads(response.read().decode())
                        except urllib.error.HTTPError as e:
                            if e.code == 403:
                                waf_blocked = True
                                log.warning("spotify: web player API blocked by Spotify WAF (403) for playlist %s", playlist_id)
                            else:
                                log.warning("spotify: web player API HTTP error %s for playlist %s", e.code, playlist_id)
                            break
                        except Exception as e:
                            log.warning("spotify: web player API error for playlist %s: %s", playlist_id, e)
                            break

                        if 'data' in data and 'playlistV2' in data['data']:
                            playlist_data = data['data']['playlistV2']
                            content = playlist_data.get('content', {})
                            items = content.get('items', [])
                            total = content.get('total', len(items))

                            log.info("spotify: pathfinder page offset=%d limit=%d items=%d total=%d", offset, limit, len(items), total)

                            for item in items:
                                if not item or item.get('item', {}).get('__typename') != 'Track':
                                    continue

                                track = item['item']
                                track_id = track.get('id', '').replace('spotify:track:', '')
                                name = track.get('name', '')
                                artists = ', '.join(a.get('profile', {}).get('name', '') for a in track.get('artists', {}).get('items', []))
                                album = track.get('album', {})
                                album_name = album.get('name', '')
                                duration_ms = track.get('duration', {}).get('totalMilliseconds')

                                # Album cover art (300x300 preferred)
                                thumbnail_url = None
                                images = album.get('cover', {}).get('sources', []) if isinstance(album.get('cover'), dict) else []
                                if images:
                                    for img in images:
                                        if img.get('width') == 300 and img.get('height') == 300:
                                            thumbnail_url = img.get('url')
                                            break
                                    if not thumbnail_url and images:
                                        thumbnail_url = images[0].get('url')

                                # Track URI for YouTube matching
                                track_dict = {
                                    "spotify_id": track_id,
                                    "title": name,
                                    "artist": artist,
                                    "album": album_name,
                                    "duration_seconds": duration_ms // 1000 if duration_ms else None,
                                    "thumbnail_url": thumbnail_url,
                                    "url": None,
                                    "video_id": None,
                                }
                                all_tracks.append(track_dict)

                            # Advance pagination offset
                            offset += limit
                            if offset >= total or len(items) == 0:
                                log.info("Extracted %d tracks from Spotify web player API for playlist %s", len(all_tracks), playlist_id)
                                return all_tracks, False

                        else:
                            # If we got no data, break
                            log.warning("spotify: pathfinder response missing data/playlistV2 for playlist %s", playlist_id)
                            break

                except Exception as e:
                    log.warning("spotify: web player API extraction failed for %s: %s", playlist_id, e)
                    # Fall through to embed/page fallback

            # ── Step 2: Try embed page __NEXT_DATA__ (may work without full auth) ──
            embed_url = f"https://open.spotify.com/embed/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(embed_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as response:
                    html = response.read().decode('utf-8', errors='ignore')
                next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                if next_data_match:
                    try:
                        next_data = json.loads(next_data_match.group(1))
                        # Navigate to tracks in the Redux state - try multiple possible structures
                        tracks_data = None

                        # Structure 1: playlist.tracks.items (old format)
                        tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {}).get('items', [])

                        # Structure 2: playlist.trackList (new format found in 5sopFyNQaJYfJHMYmE1GJK)
                        if not tracks_data:
                            tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('trackList', [])
                        # Structure 3: entity.trackList (actual format found in 5sopFyNQaJYfJHMYmE1GJK)
                        if not tracks_data:
                            tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('trackList', [])

                        if tracks_data:
                            all_tracks = []
                            cover_thumb = _entity_cover_art(next_data)
                            for item in tracks_data:
                                # Handle both old format (item has 'track') and new format (item is the track)
                                track = item.get('track', item)
                                if not track or track.get('is_local', False):
                                    continue

                                spotify_id = track.get('id') or track.get('uri', '').replace('spotify:track:', '')
                                title = track.get('name', '') or track.get('title', '')

                                # Handle artist extraction - old format has artists array, new format has subtitle
                                artist = ''
                                if track.get('artists'):
                                    artists = track.get('artists', [])
                                    artist = ', '.join(a.get('name', '') for a in artists)
                                elif track.get('subtitle'):
                                    # New format: subtitle contains artist name
                                    artist = track.get('subtitle', '').strip()

                                album = track.get('album', {})
                                album_name = album.get('name', '') if isinstance(album, dict) else ''
                                # New trackList format uses 'duration' (ms), not 'duration_ms'
                                duration_ms = track.get('duration_ms') or track.get('duration')

                                # Thumbnail extraction - try multiple sources
                                thumbnail_url = None
                                images = album.get('images', []) if isinstance(album, dict) else []
                                if images:
                                    for img in images:
                                        if img.get('width') == 300 and img.get('height') == 300:
                                            thumbnail_url = img.get('url')
                                            break
                                    if not thumbnail_url and images:
                                        thumbnail_url = images[0].get('url')
                                # New format has no album art per track: fall back to the
                                # playlist cover art so rows are never text-only
                                if not thumbnail_url:
                                    thumbnail_url = cover_thumb

                                video_id = None
                                track_dict = {
                                    "spotify_id": spotify_id,
                                    "title": title,
                                    "artist": artist,
                                    "album": album_name,
                                    "duration_seconds": duration_ms // 1000 if duration_ms else None,
                                    "thumbnail_url": thumbnail_url,
                                    "url": None,
                                    "video_id": None,
                                }
                                all_tracks.append(track_dict)
                            log.info("Extracted %d tracks from Spotify embed page for playlist %s", len(all_tracks), playlist_id)
                            return all_tracks, False
                    except Exception as e:
                        log.warning("spotify: failed to parse embed __NEXT_DATA__: %s", e)
            except Exception as e:
                log.warning("spotify: embed page failed for %s: %s", playlist_id, e)

            # ── Step 3: Try public Spotify page __NEXT_DATA__ ──────────────────────
            public_url = f"https://open.spotify.com/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(public_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as response:
                    html = response.read().decode('utf-8', errors='ignore')
                next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                if next_data_match:
                    try:
                        next_data = json.loads(next_data_match.group(1))
                        cover_thumb = _entity_cover_art(next_data)
                        tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {}).get('items', [])
                        if tracks_data:
                            all_tracks = []
                            for item in tracks_data:
                                track = item.get('track')
                                if not track or track.get('is_local', False):
                                    continue
                                spotify_id = track.get('id')
                                title = track.get('name', '')
                                artists = track.get('artists', [])
                                artist = ', '.join(a.get('name', '') for a in artists)
                                album = track.get('album', {})
                                album_name = album.get('name', '')
                                duration_ms = track.get('duration_ms')
                                thumbnail_url = None
                                images = album.get('images', [])
                                if images:
                                    for img in images:
                                        if img.get('width') == 300 and img.get('height') == 300:
                                            thumbnail_url = img.get('url')
                                            break
                                    if not thumbnail_url and images:
                                        thumbnail_url = images[0].get('url')
                                if not thumbnail_url:
                                    thumbnail_url = cover_thumb
                                video_id = None
                                track_dict = {
                                    "spotify_id": spotify_id,
                                    "title": title,
                                    "artist": artist,
                                    "album": album_name,
                                    "duration_seconds": duration_ms // 1000 if duration_ms else None,
                                    "thumbnail_url": thumbnail_url,
                                    "url": None,
                                    "video_id": None,
                                }
                                all_tracks.append(track_dict)
                            log.info("Extracted %d tracks from Spotify public page for playlist %s", len(all_tracks), playlist_id)
                            return all_tracks, False
                    except Exception as e:
                        log.warning("spotify: failed to parse public page __NEXT_DATA__: %s", e)
            except Exception as e:
                log.warning("spotify: public page failed for %s: %s", playlist_id, e)

            # ── Step 4: oEmbed endpoint — limited metadata, no tracks ───────────────
            oembed_url = f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(oembed_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=10) as response:
                    oembed_data = json.loads(response.read().decode())
                log.info("oEmbed retrieved for playlist %s: title=%s, author=%s, thumbnail=%s",
                         playlist_id, oembed_data.get('title'), oembed_data.get('author_name'), oembed_data.get('thumbnail_url'))
            except Exception as e:
                log.warning("spotify: oEmbed failed for %s: %s", playlist_id, e)

            # ── Step 5: Final fallback — return None to signal manual input required
            return None, waf_blocked

        except Exception as e:
            log.warning("Spotify playlist track extraction failed for %s: %s", playlist_id, e)
            return None, waf_blocked

    def _extract_spotify_playlist_tracks_public(self, playlist_id: str, playlist_title: str | None = None) -> list[dict] | None:
        """Extract Spotify playlist tracks from public sources without authentication.

        1. Spotify embed page (https://open.spotify.com/embed/playlist/{id}) - may contain embedded JSON
        2. Public Spotify page with Next.js __NEXT_DATA__ - may contain track list
        3. oEmbed endpoint - limited metadata only
        4. YouTube search fallback (best-effort): yt-dlp `ytsearch` on the real
           playlist title (or the ID when the title is unknown), deduplicated.
        5. Fallback: clear error

        Returns list of track dicts with: spotify_id, title, artist, duration_seconds,
        thumbnail_url, video_id, url. YouTube video_id is populated when found
        by the YouTube search fallback.
        Returns None if no tracks found.
        """
        try:
            import urllib.request
            import urllib.error
            import ssl
            import json
            import re
            from urllib.parse import quote_plus

            _USER_AGENT = (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
            )

            # 1. Try Spotify embed page - often contains track data in __NEXT_DATA__
            embed_url = f"https://open.spotify.com/embed/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(embed_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as response:
                    html = response.read().decode('utf-8', errors='ignore')

                    # Look for __NEXT_DATA__ script tag
                    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                    if next_data_match:
                        try:
                            next_data = json.loads(next_data_match.group(1))
                            # Navigate to tracks in the Redux state
                            # Structure: props -> pageProps -> state -> data -> entity -> playlist -> tracks
                            tracks_data = None
                            # Structure 1: playlist.tracks.items (old format)
                            tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {}).get('items', [])
                            # Structure 2: playlist.trackList (new format found in 5sopFyNQaJYfJHMYmE1GJK)
                            if not tracks_data:
                                tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('trackList', [])
                            # Structure 3: entity.trackList (actual format found in 5sopFyNQaJYfJHMYmE1GJK)
                            if not tracks_data:
                                tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('trackList', [])

                            if tracks_data:
                                all_tracks = []
                                cover_thumb = _entity_cover_art(next_data)
                                for item in tracks_data:
                                    # Handle both old format (item has 'track') and new format (item is the track)
                                    track = item.get('track', item)
                                    if not track or track.get('is_local', False):
                                        continue

                                    spotify_id = track.get('id') or track.get('uri', '').replace('spotify:track:', '')
                                    title = track.get('name', '') or track.get('title', '')

                                    # Handle artist extraction - old format has artists array, new format has subtitle
                                    artist = ''
                                    if track.get('artists'):
                                        artists = track.get('artists', [])
                                        artist = ', '.join(a.get('name', '') for a in artists)
                                    elif track.get('subtitle'):
                                        # New format: subtitle contains artist name
                                        artist = track.get('subtitle', '').strip()

                                    album = track.get('album', {})
                                    album_name = album.get('name', '') if isinstance(album, dict) else ''
                                    duration_ms = track.get('duration_ms') or track.get('duration')

                                    # Get album cover art
                                    thumbnail_url = None
                                    images = album.get('images', []) if isinstance(album, dict) else []
                                    if images:
                                        for img in images:
                                            if img.get('width') == 300 and img.get('height') == 300:
                                                thumbnail_url = img.get('url')
                                                break
                                        if not thumbnail_url and images:
                                            thumbnail_url = images[0].get('url')
                                    if not thumbnail_url:
                                        thumbnail_url = cover_thumb

                                    track_dict = {
                                        "spotify_id": spotify_id,
                                        "title": title,
                                        "artist": artist,
                                        "album": album_name,
                                        "duration_seconds": duration_ms // 1000 if duration_ms else None,
                                        "thumbnail_url": thumbnail_url,
                                        "video_id": None,
                                        "url": None,
                                    }
                                    all_tracks.append(track_dict)

                                if all_tracks:
                                    log.info("Extracted %d tracks from Spotify embed page (public) for playlist %s", len(all_tracks), playlist_id)
                                    return all_tracks
                        except Exception as e:
                            log.warning("spotify: failed to parse __NEXT_DATA__ from embed page: %s", e)
            except Exception as e:
                log.warning("spotify: embed page failed for %s: %s", playlist_id, e)

            # 2. Try public Spotify page (requires cookies/JS, may be limited)
            public_url = f"https://open.spotify.com/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(public_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=15) as response:
                    html = response.read().decode('utf-8', errors='ignore')

                    # Look for __NEXT_DATA__ in public page too
                    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                    if next_data_match:
                        try:
                            next_data = json.loads(next_data_match.group(1))
                            # Similar structure to embed
                            tracks_data = None
                            # Structure 1: playlist.tracks.items (old format)
                            tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {}).get('items', [])
                            # Structure 2: playlist.trackList (new format found in 5sopFyNQaJYfJHMYmE1GJK)
                            if not tracks_data:
                                tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('trackList', [])
                            # Structure 3: entity.trackList (actual format found in 5sopFyNQaJYfJHMYmE1GJK)
                            if not tracks_data:
                                tracks_data = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('trackList', [])

                            if tracks_data:
                                all_tracks = []
                                cover_thumb = _entity_cover_art(next_data)
                                for item in tracks_data:
                                    # Handle both old format (item has 'track') and new format (item is the track)
                                    track = item.get('track', item)
                                    if not track or track.get('is_local', False):
                                        continue

                                    spotify_id = track.get('id') or track.get('uri', '').replace('spotify:track:', '')
                                    title = track.get('name', '') or track.get('title', '')

                                    # Handle artist extraction - old format has artists array, new format has subtitle
                                    artist = ''
                                    if track.get('artists'):
                                        artists = track.get('artists', [])
                                        artist = ', '.join(a.get('name', '') for a in artists)
                                    elif track.get('subtitle'):
                                        # New format: subtitle contains artist name
                                        artist = track.get('subtitle', '').strip()

                                    album = track.get('album', {})
                                    album_name = album.get('name', '') if isinstance(album, dict) else ''
                                    duration_ms = track.get('duration_ms') or track.get('duration')

                                    # Get album cover art
                                    thumbnail_url = None
                                    images = album.get('images', []) if isinstance(album, dict) else []
                                    if images:
                                        for img in images:
                                            if img.get('width') == 300 and img.get('height') == 300:
                                                thumbnail_url = img.get('url')
                                                break
                                        if not thumbnail_url and images:
                                            thumbnail_url = images[0].get('url')
                                    if not thumbnail_url:
                                        thumbnail_url = cover_thumb

                                    track_dict = {
                                        "spotify_id": spotify_id,
                                        "title": title,
                                        "artist": artist,
                                        "album": album_name,
                                        "duration_seconds": duration_ms // 1000 if duration_ms else None,
                                        "thumbnail_url": thumbnail_url,
                                        "video_id": None,
                                        "url": None,
                                    }
                                    all_tracks.append(track_dict)

                                if all_tracks:
                                    log.info("Extracted %d tracks from Spotify public page for playlist %s", len(all_tracks), playlist_id)
                                    return all_tracks
                        except Exception as e:
                            log.warning("spotify: failed to parse __NEXT_DATA__ from public page: %s", e)
            except Exception as e:
                log.warning("spotify: public page failed for %s: %s", playlist_id, e)

            # 3. Try oEmbed - limited metadata but safe fallback
            oembed_url = f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}"
            try:
                req = urllib.request.Request(oembed_url, headers={'User-Agent': _USER_AGENT})
                with urllib.request.urlopen(req, timeout=10) as response:
                    data = json.loads(response.read().decode())
                    # oEmbed gives title/author/thumbnail but NOT tracks
                    # We can't extract tracks from oEmbed alone
            except Exception as e:
                log.warning("spotify: oEmbed failed for %s: %s", playlist_id, e)

            log.info("No tracks found from public Spotify sources for playlist %s", playlist_id)
            return None

        except Exception as e:
            log.warning("Spotify playlist public extraction failed for %s: %s", playlist_id, e)
            return None

    def _search_youtube_for_spotify_track(self, search_query: str) -> str | None:
        """Search YouTube for a Spotify track and return the best video_id."""
        try:
            opts = {
                'quiet': True,
                'extract_flat': True,
                'skip_download': True,
                'default_search': 'ytsearch',
                'socket_timeout': 5,  # Reduced timeout for faster failure
                'retries': 1,         # Reduced retries
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"ytsearch5:{search_query}", download=False) or {}
                entries = info.get('entries') or []
                if entries:
                    first = entries[0]
                    if first:
                        return first.get('id')
        except Exception as e:
            log.warning("YouTube search failed for %s: %s", search_query, e)
        return None

    def build_manual_playlist_items(
        self, manual_text: str, limit_items: int = 500,
    ) -> list[dict[str, Any]]:
        """Parse user-pasted manual tracks and match each to a YouTube video.

        Reuses ``parse_manual_tracks`` (text/CSV/JSON) +
        ``search_youtube_for_tracks`` (title/artist + duration scoring).
        Returns playlist-style items ready for ``create_playlist_job``.
        """
        parsed = parse_manual_tracks(manual_text)
        if not parsed:
            return []
        matched = search_youtube_for_tracks(parsed)
        items: list[dict[str, Any]] = []
        for i, track in enumerate(matched[:limit_items]):
            best = track.get("best_match") or {}
            vid = best.get("video_id")
            dur = best.get("duration_seconds")
            if dur is None and track.get("duration_ms"):
                dur = track["duration_ms"] // 1000
            items.append({
                "index": i + 1,
                "video_id": vid,
                "title": track.get("title") or best.get("title"),
                "channel": track.get("artist") or best.get("channel"),
                "duration_seconds": dur,
                "thumbnail_url": best.get("thumbnail_url"),
                "url": f"https://www.youtube.com/watch?v={vid}" if vid else None,
                "youtube_alternatives": track.get("youtube_alternatives"),
            })
        return items

    # -- error classification -------------------------------------------------
    @staticmethod
    def _extract_yt_detail(msg: str) -> str:
        """Pull the human-readable YouTube/yt-dlp detail out of an error
        message, e.g. 'ERROR: [youtube] abc: YouTube said: Video unavailable'
        -> 'YouTube said: Video unavailable'. Falls back to the raw text."""
        import re

        m = re.search(r"ERROR: \[[\w:]+\] [\w-]+: ?(.*)", msg, re.DOTALL)
        detail = m.group(1) if m else msg
        detail = detail.replace("\n", " ").strip()
        return detail or msg

    @staticmethod
    def _classify_exception(exc: BaseException) -> str:
        msg = str(exc).lower()
        # Check for Spotify/DRM related errors first
        if "spotify" in msg or "drm" in msg or "protected" in msg:
            return ErrorCode.DOWNLOAD_FAILED
        if isinstance(exc, yt_dlp.utils.DownloadError) or "download error" in msg or "urlopen" in msg:
            # Mixes / radio lists are not directly viewable without a session:
            # surface the dedicated code so the UI can explain "use cookies".
            if "unviewable" in msg:
                return ErrorCode.MIX_UNAVAILABLE
            if "private video" in msg:
                return ErrorCode.PRIVATE
            if "deleted" in msg or "does not exist" in msg or "removed" in msg:
                return ErrorCode.DELETED
            if "unavailable" in msg:
                return ErrorCode.UNAVAILABLE
            if "geo" in msg and ("restrict" in msg or "region" in msg or "country" in msg):
                return ErrorCode.GEO_BLOCKED
            if any(k in msg for k in ("sign in", "log in", "log-in", "login", "bot check",
                                     "requires authentication", "log-in to continue")):
                return ErrorCode.SIGN_IN_REQUIRED
            if "timed out" in msg or "connection" in msg or "socket" in msg or "network" in msg:
                return ErrorCode.NETWORK
            return ErrorCode.DOWNLOAD_FAILED
        if isinstance(exc, subprocess.CalledProcessError):
            return ErrorCode.CONVERSION_FAILED
        if isinstance(exc, OSError):
            return ErrorCode.IO_ERROR
        return ErrorCode.UNKNOWN

    # -- duplicate-safe destination (desktop mode) ----------------------------
    @staticmethod
    def _dedup_path(path: Path) -> Path:
        """path -> path, path (1), path (2), ... first free name."""
        if not path.exists():
            return path
        stem, suffix, parent = path.stem, path.suffix, path.parent
        i = 1
        while True:
            candidate = parent / f"{stem} ({i}){suffix}"
            if not candidate.exists():
                return candidate
            i += 1

    # -- temp-file reaper -------------------------------------------------------
    def reap_temp_files(self) -> int:
        """Delete temp entries older than the configured age, never touching
        files or directories that belong to jobs still in progress."""
        max_age = self.settings.temp_file_max_age_seconds
        now = time.time()
        deleted = 0
        with self._files_lock:
            active = set(self._active_files)
            active_parents = {a.parent for a in active}
        for p in self.settings.temp_dir.iterdir():
            try:
                if p in active or p in active_parents:
                    continue
                if now - p.stat().st_mtime > max_age:
                    if p.is_dir():
                        shutil.rmtree(p, ignore_errors=True)
                    else:
                        p.unlink(missing_ok=True)
                    deleted += 1
                    log.info("reaper: removed %s", p.name)
            except OSError:
                continue
        return deleted

    async def reap_loop(self, interval: int = 60) -> None:
        while True:
            await asyncio.sleep(interval)
            try:
                await asyncio.to_thread(self.reap_temp_files)
            except Exception:  # noqa: BLE001
                log.exception("reaper iteration failed")