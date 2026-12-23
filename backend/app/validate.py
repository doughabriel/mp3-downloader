"""URL validation for supported YouTube and Spotify domains.

Phase 2 accepts individual videos, Shorts, and (recognizes) playlist links.
Only well-formed YouTube URLs pass. Any other host or scheme is rejected.
Now also accepts public Spotify playlist and track URLs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

_ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
}

_ALLOWED_SPOTIFY_HOSTS = {"open.spotify.com"}

_VIDEO_RE = re.compile(r"^(?:[A-Za-z0-9_-]{11})$")
_PLAYLIST_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")


@dataclass
class ValidatedUrl:
    raw: str
    video_id: str | None
    playlist_id: str | None
    is_playlist: bool
    is_short: bool
    is_radio: bool = False
    is_spotify: bool = False
    spotify_type: str = "track"  # "track" or "playlist"


def is_youtube_url(url: str) -> bool:
    """Return True if the URL points to one of the allowed YouTube domains."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    # Allow bare "youtube.com" and "youtu.be" (no subdomain) plus the subdomains.
    if host == "youtu.be":
        return True
    if host.endswith("youtube.com"):
        # Only accept youtube.com and the subdomains we explicitly allow.
        return host in _ALLOWED_YOUTUBE_HOSTS or host == "youtube.com"
    return False


def is_spotify_url(url: str) -> bool:
    """Return True if the URL points to open.spotify.com."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    return host in _ALLOWED_SPOTIFY_HOSTS


def normalize_single_video_url(url: str) -> str:
    """Return a clean, single-video URL.

    YouTube "radio" / Mix links look like
    ``https://www.youtube.com/watch?v=<id>&list=RD<id>&start_radio=1&pp=...``
    and regular links often carry tracking params (``si``, ``app`` and
    friends). For the single-video flow we rebuild the URL with ONLY the
    video id, so yt-dlp never misinterprets the link as a playlist/mix.
    URLs without a video id (real playlist links, ...) are returned
    unchanged.
    """
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return url
    host = (parsed.hostname or "").lower()

    if host == "youtu.be":
        first = (parsed.path or "").lstrip("/").split("/")[0]
        if _VIDEO_RE.match(first):
            return f"https://www.youtube.com/watch?v={first}"
        return url

    if not host.endswith("youtube.com"):
        return url

    for pair in (parsed.query or "").split("&"):
        if pair.startswith("v="):
            vid = pair[2:].split("/")[0]
            if _VIDEO_RE.match(vid):
                return f"https://www.youtube.com/watch?v={vid}"
    return url


def validate_and_parse(url: str) -> ValidatedUrl | None:
    """Parse a user-supplied URL. Returns None when the input is not a valid
    YouTube URL, or when it contains a path that yt-dlp would treat as
    arbitrary content (we only allow the YouTube paths we understand).

    Also accepts Spotify URLs and returns a ValidatedUrl with is_spotify=True.
    """
    if not url or not url.strip():
        return None
    url = url.strip()

    # Check YouTube first
    if is_youtube_url(url):
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        path = parsed.path or ""
        query = parsed.query or ""

        video_id: str | None = None
        playlist_id: str | None = None
        is_playlist = False
        is_short = False
        is_radio = False

        if host == "youtu.be":
            first = path.lstrip("/").split("/")[0]
            if _VIDEO_RE.match(first):
                video_id = first
            else:
                return None

        elif host in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"):
            segs = [s for s in path.split("/") if s]
            if len(segs) == 0:
                return None

            if segs[0] == "watch":
                for kv in query.split("&"):
                    if kv.startswith("v="):
                        candidate = kv[2:].split("/")[0]
                        if _VIDEO_RE.match(candidate):
                            video_id = candidate
                        break
                if not video_id:
                    m = re.search(r"list=(RD[A-Za-z0-9_-]+)", query.lower())
                    if m:
                        playlist_id = m.group(1)
                        # Only treat as playlist if no video_id is present.
                        if not video_id:
                            is_playlist = True
                        is_radio = True
                    elif "start_radio=1" in query.lower():
                        is_radio = True
                if "start_radio=1" in query.lower():
                    is_radio = True

            elif segs[0] == "shorts":
                if len(segs) > 1 and _VIDEO_RE.match(segs[1]):
                    video_id = segs[1]
                    is_short = True
                else:
                    return None

            elif segs[0] == "playlist":
                for kv in query.split("&"):
                    if kv.startswith("list="):
                        candidate = kv[5:].strip()
                        if _PLAYLIST_RE.match(candidate):
                            playlist_id = candidate
                        break
                if not playlist_id:
                    return None
                is_playlist = True
                if playlist_id.startswith("RD") or "start_radio=1" in query.lower():
                    is_radio = True

            elif segs[0] == "embed":
                if len(segs) > 1 and _VIDEO_RE.match(segs[1]):
                    video_id = segs[1]
                else:
                    return None

            elif segs[0] == "v":
                if len(segs) > 1 and _VIDEO_RE.match(segs[1]):
                    video_id = segs[1]
                else:
                    return None

            elif segs[0] == "channel" and len(segs) > 1:
                return None

            elif segs[0] == "live" and len(segs) > 1:
                if _VIDEO_RE.match(segs[1]):
                    video_id = segs[1]
                else:
                    return None

            else:
                return None

        if not video_id and not playlist_id:
            return None

        # Radio/Mix links with a video ID should be treated as single videos.
        # The user picked a specific video from the radio stream, not the whole mix.
        if is_radio and video_id:
            is_playlist = False

        return ValidatedUrl(
            raw=url,
            video_id=video_id,
            playlist_id=playlist_id,
            is_playlist=is_playlist,
            is_short=is_short,
            is_radio=is_radio,
        )

    # Check Spotify
    if is_spotify_url(url):
        parsed = urlparse(url)
        path = parsed.path or ""
        host = (parsed.hostname or "").lower()

        spotify_type = "track"
        video_id: str | None = None
        playlist_id: str | None = None

        # Track URL: open.spotify.com/track/<id>
        track_parts = path.split("/")
        if len(track_parts) >= 2 and track_parts[1] == "track":
            spotify_type = "track"
            video_id = track_parts[2]
        # Playlist URL: open.spotify.com/playlist/<id>
        elif len(track_parts) >= 2 and track_parts[1] == "playlist":
            spotify_type = "playlist"
            playlist_id = track_parts[2]

        # Album URL: open.spotify.com/album/<id> — treat as single track for now
        elif len(track_parts) >= 2 and track_parts[1] == "album":
            spotify_type = "track"
            video_id = track_parts[2]

        if not video_id and not playlist_id:
            return None

        return ValidatedUrl(
            raw=url,
            video_id=video_id,
            playlist_id=playlist_id,
            is_playlist=bool(playlist_id),
            is_short=False,
            is_radio=False,
            is_spotify=True,
            spotify_type=spotify_type,
        )

    return None