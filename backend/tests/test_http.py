"""Tests for the RFC 6266 Content-Disposition builder."""

from app.http import content_disposition_attachment


def test_ascii_name():
    cd = content_disposition_attachment("Rick Astley - Never Gonna Give You Up.mp3")
    assert cd.startswith("attachment;")
    assert 'filename="Rick Astley - Never Gonna Give You Up.mp3"' in cd
    assert "filename*=UTF-8''" in cd


def test_non_ascii_name_utf8():
    cd = content_disposition_attachment("Café - Chanson française.mp3")
    # ASCII fallback must not contain non-ascii characters
    fallback = cd.split("filename=")[1].split('"')[1]
    assert all(ord(c) < 128 for c in fallback)
    # The UTF-8 part must be percent-encoded and carry the full name
    assert "filename*=UTF-8''" in cd
    from urllib.parse import unquote

    utf8_part = cd.split("filename*=UTF-8''")[1]
    assert unquote(utf8_part) == "Café - Chanson française.mp3"


def test_quotes_are_neutralized_in_fallback():
    cd = content_disposition_attachment('bad"quote.mp3', "song.mp3")
    fallback = cd.split("filename=")[1].split('"')[1]
    assert '"' not in fallback


def test_empty_name_uses_fallback():
    cd = content_disposition_attachment("", "song.mp3")
    assert "filename=" in cd
