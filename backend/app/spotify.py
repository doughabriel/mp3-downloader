"""Spotify metadata extraction using public endpoints (Phase 5).

Uses Spotify's public oEmbed and album/track/playlist endpoints to get
metadata without API keys. All data is publicly available via web scraping.

No OAuth, no API keys required for basic track/album/playlist info.
"""
from __future__ import annotations

import json
import re
import ssl
import urllib.request
import urllib.error
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from . import clean as clean_mod
from .logging_setup import get_logger

log = get_logger()

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)


def _spotify_oembed(url: str) -> Optional[Dict[str, Any]]:
    """Fetch oEmbed data for a Spotify URL. Returns None on failure."""
    oembed_url = f"https://open.spotify.com/oembed?url={url}"
    req = urllib.request.Request(oembed_url, headers={'User-Agent': _USER_AGENT})
    try:
        # Create SSL context that doesn't verify certificates (for Spotify's certificate issues)
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(req, timeout=10, context=context) as response:
            return json.loads(response.read().decode())
    except (urllib.error.URLError, json.JSONDecodeError, ValueError) as e:
        log.warning("spotify: oembed failed for %s: %s", url, e)
        return None


def _parse_spotify_id(path: str) -> Tuple[Optional[str], Optional[str]]:
    """Parse Spotify URL path into (type, id). Returns (None, None) on failure."""
    parts = [p for p in path.strip('/').split('/') if p]
    if len(parts) < 2:
        return None, None

    spotify_type, identifier = parts[0], parts[1]
    if spotify_type in ("track", "playlist", "album"):
        return spotify_type, identifier
    return None, None


def extract_spotify_track_info(url: str) -> Optional[Dict[str, Any]]:
    """Extract Spotify track info via public oEmbed endpoint.

    Returns dict with: type, spotify_id, title, artist, album, duration_ms,
    thumbnail_url, search_query, or None if extraction fails.
    """
    parsed = urlparse(url)
    spotify_type, identifier = _parse_spotify_id(parsed.path)
    if not spotify_type:
        return None

    # Get basic info via oEmbed
    oembed = _spotify_oembed(url)
    if not oembed:
        return None

    title = oembed.get('title', '')
    thumbnail_url = oembed.get('thumbnail_url')

    # Extract artist from title if possible (format: "Track Name - Artist")
    artist = ''
    if ' - ' in title:
        parts = title.split(' - ', 1)
        title = parts[0].strip()
        artist = parts[1].strip()

    # Try to get more details via album/track endpoints
    if spotify_type == "track":
        # Use the album endpoint to get duration and album info
        album_data = _spotify_album_from_track(identifier)
        if album_data:
            artist = album_data.get('artist', artist)
            album = album_data.get('album', '')
            duration_ms = album_data.get('duration_ms')
        else:
            album = ''
            duration_ms = None
    elif spotify_type == "playlist":
        # For playlists, we don't get track count/duration easily without API
        # oEmbed gives title, we'll treat as generic playlist
        album = ''
        duration_ms = None
        artist = ''
    elif spotify_type == "album":
        # Album - could extract track list but for now treat as single track
        # using the album's main info
        album_data = _spotify_album_info(identifier)
        if album_data:
            title = album_data.get('title', title)
            artist = album_data.get('artist', artist)
            album = album_data.get('album', title)
            duration_ms = album_data.get('duration_ms')
        else:
            album = ''
            duration_ms = None
            artist = ''

    # Build YouTube search query
    if artist and title:
        search_query = f"ytsearch:{title} {artist}"
    elif title:
        search_query = f"ytsearch:{title}"
    else:
        search_query = f"ytsearch:{identifier}"

    return {
        "type": spotify_type,
        "spotify_id": identifier,
        "title": clean_mod.clean_title(title),
        "artist": artist,
        "album": clean_mod.clean_title(album) if album else None,
        "duration_ms": duration_ms,
        "thumbnail_url": thumbnail_url,
        "search_query": search_query,
    }


def _spotify_album_from_track(track_id: str) -> Optional[Dict[str, Any]]:
    """Get album info for a track using the track's oEmbed (limited info)."""
    # Note: Spotify's oEmbed for tracks gives limited info.
    # We could scrape the track page, but oEmbed is the only public endpoint.
    # For now, return None - the oEmbed already gave us what we can.
    return None


def _spotify_album_info(album_id: str) -> Optional[Dict[str, Any]]:
    """Get album info via oEmbed."""
    url = f"https://open.spotify.com/album/{album_id}"
    oembed = _spotify_oembed(url)
    if not oembed:
        return None

    title = oembed.get('title', '')
    thumbnail_url = oembed.get('thumbnail_url')

    # Try to extract artist from title
    artist = ''
    if ' - ' in title:
        parts = title.split(' - ', 1)
        title = parts[0].strip()
        artist = parts[1].strip()

    return {
        'title': title,
        'artist': artist,
        'album': title,
        'duration_ms': None,  # Album duration not available via oEmbed
        'thumbnail_url': thumbnail_url,
    }


def search_youtube_alternatives(search_query: str, max_results: int = 5) -> List[Dict[str, Any]]:
    """Search YouTube for alternatives using yt-dlp.

    Returns list of dicts with: video_id, title, channel, duration_seconds, thumbnail_url, url
    """
    import yt_dlp

    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'extract_flat': True,
        'skip_download': True,
        'default_search': 'ytsearch',
        'ignoreerrors': True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(search_query, download=False)
            if not info or 'entries' not in info:
                return []

            alternatives = []
            for entry in info['entries'][:max_results]:
                if not entry:
                    continue
                alternatives.append({
                    'video_id': entry.get('id'),
                    'title': entry.get('title'),
                    'channel': entry.get('uploader') or entry.get('channel'),
                    'duration_seconds': entry.get('duration'),
                    'thumbnail_url': entry.get('thumbnail'),
                    'url': entry.get('webpage_url') or f"https://www.youtube.com/watch?v={entry.get('id')}",
                })
            return alternatives
    except Exception as e:
        log.warning("spotify: youtube search failed for %s: %s", search_query, e)
        return []


def rank_youtube_alternatives(
    alternatives: List[Dict[str, Any]],
    spotify_title: str,
    spotify_artist: str,
    spotify_duration_ms: Optional[int]
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    """Rank YouTube alternatives by relevance to Spotify track.

    Returns (best_match, remaining_alternatives).
    """
    if not alternatives:
        return None, []

    def score_candidate(cand: Dict[str, Any]) -> float:
        score = 0.0
        title = (cand.get('title') or '').lower()
        channel = (cand.get('channel') or '').lower()
        duration = cand.get('duration_seconds')

        # Title/artist matching
        spotify_title_lower = spotify_title.lower()
        spotify_artist_lower = spotify_artist.lower()

        # Exact title match
        if spotify_title_lower in title:
            score += 30
        if spotify_artist_lower in title:
            score += 20
        if spotify_artist_lower in channel:
            score += 10

        # Duration matching (within 10%)
        if duration and spotify_duration_ms:
            spotify_seconds = spotify_duration_ms / 1000
            if abs(duration - spotify_seconds) < 1:
                score += 20
            elif abs(duration - spotify_seconds) < 3:
                score += 10
            elif abs(duration - spotify_seconds) < 10:
                score += 5

        # Penalties for undesirable versions
        penalty_terms = ['cover', 'live', 'karaoke', 'remix', 'slowed', 'reverb', 'tribute', 'instrumental']
        for term in penalty_terms:
            if term in title:
                score -= 15

        # Bonus for official/vevo/artist channel
        if any(x in channel for x in ['vevo', 'official', 'topic', 'music']):
            score += 10

        return score

    scored = [(cand, score_candidate(cand)) for cand in alternatives]
    scored.sort(key=lambda x: x[1], reverse=True)

    if scored:
        best = scored[0][0]
        rest = [cand for cand, _ in scored[1:]]
        return best, rest
    return None, alternatives


def embed_spotify_tags(mp3_path: str, metadata: Dict[str, Any]) -> bool:
    """Write Spotify metadata to MP3 file using mutagen.

    Args:
        mp3_path: Path to the MP3 file
        metadata: Dict with title, artist, album, track_number, total_tracks, thumbnail_url

    Returns: True on success, False on failure
    """
    try:
        from mutagen.id3 import ID3, TIT2, TPE1, TALB, TRCK, TCON, APIC
        from mutagen.mp3 import MP3
        import urllib.request
        import io

        audio = MP3(mp3_path, ID3=ID3)

        # Add ID3 tags
        if metadata.get('title'):
            audio.tags.add(TIT2(encoding=3, text=metadata['title']))
        if metadata.get('artist'):
            audio.tags.add(TPE1(encoding=3, text=metadata['artist']))
        if metadata.get('album'):
            audio.tags.add(TALB(encoding=3, text=metadata['album']))
        if metadata.get('track_number') and metadata.get('total_tracks'):
            audio.tags.add(TRCK(encoding=3, text=f"{metadata['track_number']}/{metadata['total_tracks']}"))

        # Add cover art
        if metadata.get('thumbnail_url'):
            try:
                req = urllib.request.Request(
                    metadata['thumbnail_url'],
                    headers={'User-Agent': _USER_AGENT}
                )
                with urllib.request.urlopen(req, timeout=10) as response:
                    cover_data = response.read()

                # Re-encode as JPEG to ensure standard format
                from PIL import Image
                img = Image.open(io.BytesIO(cover_data))
                img = img.convert('RGB')
                img.thumbnail((512, 512), Image.Resampling.LANCZOS)

                buf = io.BytesIO()
                img.save(buf, format='JPEG', quality=95)
                cover_data = buf.getvalue()

                audio.tags.add(APIC(
                    encoding=3,
                    mime='image/jpeg',
                    type=3,  # Cover (front)
                    desc='Cover',
                    data=cover_data
                ))
            except Exception as e:
                log.warning("spotify: cover embed failed: %s", e)

        audio.save(v2_version=3)
        return True
    except Exception as e:
        log.warning("spotify: ID3 embed failed: %s", e)
        return False


__all__ = [
    "extract_spotify_track_info",
    "search_youtube_alternatives",
    "rank_youtube_alternatives",
    "embed_spotify_tags",
]