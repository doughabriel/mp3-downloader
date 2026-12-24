"""YouTube matching algorithm for Spotify tracks.

Implements a robust matching system that:
1. Searches YouTube for each Spotify track
2. Scores candidates by title/artist similarity + duration delta
3. Penalties for live/remix/extended versions outside tolerance
4. Returns best match + alternatives for user selection
"""

from __future__ import annotations

import re
import logging
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import quote_plus

log = logging.getLogger(__name__)


def calculate_similarity_score(
    candidate_title: str,
    candidate_channel: str,
    spotify_title: str,
    spotify_artist: str,
    candidate_duration: Optional[int],
    spotify_duration_ms: Optional[int],
    duration_tolerance: float = 0.15,  # ±15%
) -> float:
    """Calculate a similarity score between a YouTube candidate and Spotify track.

    Args:
        candidate_title: YouTube video title
        candidate_channel: YouTube channel name
        spotify_title: Spotify track title
        spotify_artist: Spotify track artist
        candidate_duration: YouTube video duration in seconds
        spotify_duration_ms: Spotify track duration in milliseconds
        duration_tolerance: Allowed duration difference (default ±15%)

    Returns:
        Score from 0-100 (higher is better match)
    """
    score = 0.0

    # Normalize strings
    cand_title = candidate_title.lower().strip()
    cand_channel = candidate_channel.lower().strip()
    spot_title = spotify_title.lower().strip()
    spot_artist = spotify_artist.lower().strip()

    # Title/artist matching (exact matches get higher scores)
    if spot_title in cand_title:
        score += 30
    if spot_artist in cand_title:
        score += 20
    if spot_artist in cand_channel:
        score += 10

    # Duration matching (within tolerance)
    if candidate_duration is not None and spotify_duration_ms is not None:
        spotify_seconds = spotify_duration_ms / 1000
        diff = abs(candidate_duration - spotify_seconds)
        diff_ratio = diff / spotify_seconds if spotify_seconds > 0 else 1.0

        if diff_ratio <= 0.05:  # ±5%
            score += 20
        elif diff_ratio <= 0.10:  # ±10%
            score += 10
        elif diff_ratio <= duration_tolerance:  # ±15%
            score += 5
        else:
            # Outside tolerance - penalty for live/remix/extended versions
            score -= 10

    # Penalties for undesirable versions
    penalty_terms = ['live', 'remix', 'extended', 'mix', 'dj mix', 'karaoke', 'cover', 'tribute', 'instrumental']
    for term in penalty_terms:
        if term in cand_title:
            score -= 15

    # Bonus for official channels
    if any(x in cand_channel for x in ['vevo', 'official', 'topic', 'music', spotify_artist]):
        score += 10

    return max(0.0, score)


def search_youtube_for_tracks(
    tracks: List[Dict[str, Any]],
    max_results: int = 5,
    duration_tolerance: float = 0.15
) -> List[Dict[str, Any]]:
    """Search YouTube for multiple Spotify tracks and return ranked matches.

    Args:
        tracks: List of dicts with keys: title, artist, duration_ms
        max_results: Max YouTube results per track
        duration_tolerance: Duration difference tolerance (default ±15%)

    Returns:
        List of tracks with added 'youtube_alternatives' and 'best_match' fields
    """
    from app.spotify import search_youtube_alternatives, rank_youtube_alternatives

    results = []

    for track in tracks:
        title = track.get('title', '')
        artist = track.get('artist', '')
        duration_ms = track.get('duration_ms')

        if not title or not artist:
            track['youtube_alternatives'] = []
            track['best_match'] = None
            results.append(track)
            continue

        # Build search queries
        queries = [
            f"{title} {artist}",
            f"{title} {artist} official audio",
            f"{title} {artist} official video",
        ]

        all_alternatives = []
        for query in queries:
            search_query = f"ytsearch{max_results}:{quote_plus(query)}"
            alternatives = search_youtube_alternatives(search_query, max_results=max_results)

            # Rank alternatives using existing ranking function
            if alternatives:
                best, rest = rank_youtube_alternatives(
                    alternatives, title, artist, duration_ms
                )
                all_alternatives.extend(rest)
                if best:
                    all_alternatives.insert(0, best)

        # Remove duplicates by video_id
        seen_ids = set()
        unique_alternatives = []
        for alt in all_alternatives:
            vid = alt.get('video_id')
            if vid and vid not in seen_ids:
                seen_ids.add(vid)
                unique_alternatives.append(alt)

        # Re-score with enhanced algorithm
        scored = []
        for alt in unique_alternatives:
            alt_title = alt.get('title', '')
            alt_channel = alt.get('channel', '')
            alt_duration = alt.get('duration_seconds')

            enhanced_score = calculate_similarity_score(
                alt_title, alt_channel, title, artist,
                alt_duration, duration_ms, duration_tolerance
            )
            scored.append((alt, enhanced_score))

        scored.sort(key=lambda x: x[1], reverse=True)

        # Take top 4 alternatives + best match
        top_alternatives = [alt for alt, score in scored[:4]]
        best_match = top_alternatives[0] if top_alternatives else None

        track['youtube_alternatives'] = top_alternatives
        track['best_match'] = best_match
        results.append(track)

    return results


def parse_manual_tracks(text: str) -> List[Dict[str, Any]]:
    """Parse manual track input from user (text, JSON, CSV).

    Supported formats:
    - "Artist - Title | 3:42"
    - "Artist - Title (3:42)"
    - JSON array: [{"title": "...", "artist": "...", "duration_ms": 222000}]
    - CSV: Artist,Title,Duration
    """
    import json

    tracks = []

    # Try JSON first
    text = text.strip()
    if text.startswith('[') and text.endswith(']'):
        try:
            data = json.loads(text)
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        title = item.get('title', '').strip()
                        artist = item.get('artist', '').strip()
                        duration_ms = item.get('duration_ms') or item.get('duration')
                        if duration_ms and isinstance(duration_ms, str):
                            # Parse "3:42" or "3:42:10"
                            parts = duration_ms.split(':')
                            if len(parts) == 2:
                                duration_ms = int(parts[0]) * 60 + int(parts[1])
                            elif len(parts) == 3:
                                duration_ms = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                            else:
                                duration_ms = None
                        if title and artist:
                            tracks.append({
                                'title': title,
                                'artist': artist,
                                'duration_ms': duration_ms
                            })
            return tracks
        except json.JSONDecodeError:
            pass

    # Try CSV
    lines = text.split('\n')
    if len(lines) > 1 and ',' in lines[0]:
        for line in lines:
            parts = [p.strip() for p in line.split(',')]
            if len(parts) >= 2:
                artist = parts[0]
                title = parts[1]
                duration_ms = None
                if len(parts) >= 3:
                    dur_str = parts[2]
                    # Parse duration
                    parts = dur_str.split(':')
                    if len(parts) == 2:
                        duration_ms = int(parts[0]) * 60 + int(parts[1])
                    elif len(parts) == 3:
                        duration_ms = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                if title and artist:
                    tracks.append({
                        'title': title,
                        'artist': artist,
                        'duration_ms': duration_ms
                    })
        return tracks

    # Parse line by line: "Artist - Title | 3:42" or "Artist - Title (3:42)"
    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Extract duration
        duration_ms = None
        if '|' in line:
            parts = line.split('|')
            if len(parts) == 2:
                line = parts[0].strip()
                dur_str = parts[1].strip()
                parts = dur_str.split(':')
                if len(parts) == 2:
                    duration_ms = int(parts[0]) * 60 + int(parts[1])
                elif len(parts) == 3:
                    duration_ms = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
        elif '(' in line and ')' in line:
            # "Artist - Title (3:42)"
            import re
            match = re.search(r'\((\d+:\d+(?::\d+)?)\)$', line)
            if match:
                dur_str = match.group(1)
                parts = dur_str.split(':')
                if len(parts) == 2:
                    duration_ms = int(parts[0]) * 60 + int(parts[1])
                elif len(parts) == 3:
                    duration_ms = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
                line = line[:match.start()].strip()

        # Split by dash
        if ' - ' in line:
            parts = line.split(' - ', 1)
            artist = parts[0].strip()
            title = parts[1].strip()
            if title and artist:
                tracks.append({
                    'title': title,
                    'artist': artist,
                    'duration_ms': duration_ms
                })

    return tracks