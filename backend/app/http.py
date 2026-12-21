"""HTTP helpers shared by the download endpoints.

The Content-Disposition builder implements RFC 6266 / RFC 5987:

* ``filename="..."``    — an ASCII-only fallback so every browser saves the
                          file with a readable name,
* ``filename*=UTF-8''…`` — the percent-encoded UTF-8 name, which modern
                          browsers prefer (non-ASCII characters survive).
"""

from __future__ import annotations

from urllib.parse import quote

_FALLBACK = "download"


def content_disposition_attachment(filename: str, ascii_fallback: str | None = None) -> str:
    """Build a safe ``Content-Disposition: attachment`` value for ``filename``.

    ``filename`` is the *display* name (e.g. ``Rick Astley - Never Gonna Give
    You Up.mp3``). The ASCII fallback keeps legacy clients working; when the
    name is pure ASCII the two parameters simply agree.
    """
    name = filename or _FALLBACK
    ascii_name = name.encode("ascii", "ignore").decode("ascii").strip().replace('"', "'")
    if not ascii_name:
        ascii_name = (ascii_fallback or _FALLBACK).encode("ascii", "ignore").decode("ascii") or _FALLBACK
    utf8_encoded = quote(name)  # percent-encoded UTF-8
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{utf8_encoded}"
