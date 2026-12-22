"""Title cleaning and file-name sanitisation.

Two related, well-tested helpers:

* ``clean_title`` — removes promotional bracketed words like ``(Official
  Video)`` or ``[4K]`` from a human-readable title. Controlled rules only,
  never strips meaningful text.
* ``sanitize_filename`` — turns any cleaned title into a filename that is
  safe on Windows and on the Web (no reserved names, no forbidden
  characters, sensible length).
"""

from __future__ import annotations

import re
import unicodedata

# Promotional markers we strip when "clean title" is enabled.
# These are written in both English and Italian, plus the most common
# variants. Rules are deliberately narrow so they never damage the
# meaningful part of the title.
_PROMO_PATTERNS: list[re.Pattern[str]] = [
    # Year-suffixed bracket tags must run before the generic ones ("[Official Video] 2022")
    re.compile(r"\[[^\]]*(?:official|video|audio|lyrics|testo|4k|8k|hd|uhd|live|remaster|explicit|boosted)[^\]]*\]\s*\d{4}", re.IGNORECASE),
    re.compile(r"\(official (?:video|audio|lyrics|lyric|music video)\)", re.IGNORECASE),
    re.compile(r"\[official (?:video|audio|lyrics|lyric|music video)\]", re.IGNORECASE),
    re.compile(r"\(video ufficiale\)", re.IGNORECASE),
    re.compile(r"\[audio ufficiale\]", re.IGNORECASE),
    re.compile(r"\(lyrics\)", re.IGNORECASE),
    re.compile(r"\[lyrics\]", re.IGNORECASE),
    re.compile(r"\(official\)", re.IGNORECASE),
    re.compile(r"\[official\]", re.IGNORECASE),
    # "[video oficial]" / "(Video Oficial)" without a leading pipe/separator
    re.compile(r"\[video\s*(?:oficial|ufficiale|official)\b[^\]]*\]", re.IGNORECASE),
    re.compile(r"\(video\s*(?:oficial|ufficiale|official)\b[^)]*\)", re.IGNORECASE),
    # Pipe-separated promotional trailers: "Artist - Song | Official Video" -> "Artist - Song"
    re.compile(r"\s*[|/]\s*(?:videoclip|video|music\s?video|clip|audio|lyrics?)\s+(?:oficial|ufficiale|official|original|oficial)\b.*", re.IGNORECASE),
    re.compile(r"\s*[|/]\s*(?:videoclip|video|music\s?video|clip|audio|lyrics?)\s*$", re.IGNORECASE),
    re.compile(r"\s*[|/]\s*(?:official|ufficiale|oficial|original)\s*$", re.IGNORECASE),
    # Targeted emoji removal (preserves diacritics like ă, ș, ț, à, è, é)
    # \ufe0f = emoji variation selector, \u200d = zero-width joiner
    re.compile(r"[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U00002702-\U000027B0\U0001F900-\U0001F9FF\U0001FA70-\U0001FAFF\U00002190-\U000021FF\U00002B00-\U00002BFF\U00002300-\U000023FF\U00002600-\U000026FF\U0000FE0F\U0000200D]", re.UNICODE),
    re.compile(r"\((?:video\s?clip|videoclip|music\s?video|audio|versione\s+audio|testo|lyrics|parola|parole|4k|8k|hd|uhd|hdr|sdr|1080p|720p|60fps|fps|live|remix|remastered|explicit|bass\s?boosted)\)", re.IGNORECASE),
    re.compile(r"\[(?:video\s?clip|videoclip|music\s?video|audio|versione\s+audio|testo|lyrics|parola|parole|4k|8k|hd|uhd|hdr|sdr|1080p|720p|60fps|fps|live|remix|remastered|explicit|bass\s?boosted)\]", re.IGNORECASE),
    # Extra promotional suffixes often seen in Eastern Europe or with dates
    re.compile(r"\s*[|/]\s*official video.*$", re.IGNORECASE),
    re.compile(r"\bvideo ufficiale\b", re.IGNORECASE),
    re.compile(r"\(music video\)", re.IGNORECASE),
    re.compile(r"\[music video\]", re.IGNORECASE),
    re.compile(r"\(clip\)", re.IGNORECASE),
    re.compile(r"\[clip\]", re.IGNORECASE),
    re.compile(r"\((?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\)", re.IGNORECASE),
    re.compile(r"\[(?:4k|8k|4k60|60fps|fps|hd|uhd|hdr|sdr|1080p|720p)\]", re.IGNORECASE),
    re.compile(r"\(live\)", re.IGNORECASE),
    re.compile(r"\[live\]", re.IGNORECASE),
    re.compile(r"\(remix\)", re.IGNORECASE),
    re.compile(r"\[remix\]", re.IGNORECASE),
    re.compile(r"\(remastered\)", re.IGNORECASE),
    re.compile(r"\[remastered\]", re.IGNORECASE),
    re.compile(r"\(explicit\)", re.IGNORECASE),
    re.compile(r"\[explicit\]", re.IGNORECASE),
]

# Windows reserved device names. We match them on their own (with an
# optional trailing extension) so that "CONFIDENTIAL.TXT" is not renamed.
_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4",
    "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2", "LPT3",
    "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
}

# Characters that are never safe in a file name (Windows or on the Web).
_FORBIDDEN_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MAX_FILENAME_LEN = 150  # conservative, safe on every modern filesystem


def clean_title(title: str, *, enabled: bool = True) -> str:
    """Return a version of ``title`` with promotional markers removed.

    When ``enabled`` is False the title is returned unchanged (aside from
    stripping surrounding whitespace).
    """
    if not title:
        return ""
    t = title.strip()
    if not enabled:
        return t
    for pat in _PROMO_PATTERNS:
        t = pat.sub("", t)

    # Normalize "Artist - Title" format and remove internal duplicates
    if " - " in t:
        parts = [p.strip() for p in t.split(" - ") if p.strip()]
        if len(parts) >= 2:
            artist, rest = parts[0], parts[1:]
            song = " - ".join(rest)
            # If title starts with artist again (Artist - Artist - Song), strip it
            if song.lower().startswith(artist.lower()):
                song = re.sub(rf"^{re.escape(artist)}[-–—:| ]*", "", song, flags=re.IGNORECASE).strip()
            if song:
                t = f"{artist} - {song}"

    # Collapse the whitespace left over after removing a marker, and trim
    # any dangling " - " separators at the start or end.
    t = re.sub(r"[ \t]+", " ", t).strip()
    t = re.sub(r"^[-–—:|]+ *", "", t)
    t = re.sub(r" *[-–—:|]+$", "", t).strip()
    return t


def _strip_reserved(name: str) -> str:
    """Prefix reserved Windows device names so 'CON' does not become a device.

    A name is reserved only when the part before the first dot equals a
    device name exactly (case-insensitive); 'CONFIDENTIAL.txt' is safe.
    """
    head = name.split(".", 1)[0].upper()
    if head in _RESERVED_NAMES:
        return "_" + name
    return name


def sanitize_filename(name: str) -> str:
    """Produce a file name that is safe on Windows and on the Web.

    * Forbids the characters ``< > : " / \\ | ? *`` and control bytes.
    * Collapses duplicate spaces, drops trailing spaces/dots, and shortens
      very long names so the combined path stays within common limits.
    * Renames reserved device names (``CON``, ``PRN``, ``AUX``, ``NUL``,
      ``COM1..9``, ``LPT1..9``) with a leading underscore.
    """
    if not name:
        return "unknown"
    n = name.strip()
    n = unicodedata.normalize("NFC", n)
    # Replace forbidden characters with a space, then collapse runs.
    n = _FORBIDDEN_CHARS.sub(" ", n)
    n = re.sub(r"[ \t]+", " ", n).strip()
    # Remove trailing dots and spaces that Windows rejects.
    n = re.sub(r"[\.\s]+$", "", n)
    if not n:
        n = "unknown"
    if len(n) > _MAX_FILENAME_LEN:
        n = n[:_MAX_FILENAME_LEN].rstrip(" .")
        n = _strip_reserved(n)
    n = _strip_reserved(n)
    return n
