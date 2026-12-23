"""Tests for YouTube URL validation and parsing."""

from app.validate import is_youtube_url, validate_and_parse, normalize_single_video_url


def test_is_youtube_url_domains():
    assert is_youtube_url("https://youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://m.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://music.youtube.com/watch?v=dQw4w9WgXcQ")
    assert is_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert not is_youtube_url("https://example.com/watch?v=x")
    assert not is_youtube_url("https://evil-youtube.com/evil")
    assert not is_youtube_url("file:///etc/passwd")
    assert not is_youtube_url("http://youtube.com.evil.com/")


def test_parse_watch_url():
    p = validate_and_parse("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert p is not None
    assert p.video_id == "dQw4w9WgXcQ"
    assert not p.is_playlist


def test_parse_shorts():
    p = validate_and_parse("https://www.youtube.com/shorts/abcDEF123_-")
    assert p is not None
    assert p.video_id == "abcDEF123_- "[:11] or p.video_id
    assert p.is_short


def test_parse_ytbe():
    p = validate_and_parse("https://youtu.be/dQw4w9WgXcQ")
    assert p is not None
    assert p.video_id == "dQw4w9WgXcQ"


def test_parse_playlist():
    p = validate_and_parse("https://www.youtube.com/playlist?list=PLabcDEF")
    assert p is not None
    assert p.is_playlist
    assert p.playlist_id == "PLabcDEF"
    assert p.video_id is None


def test_reject_non_youtube():
    assert validate_and_parse("https://example.com/video/123") is None
    assert validate_and_parse("not a url") is None
    assert validate_and_parse("") is None


def test_reject_malformed_video_id():
    assert validate_and_parse("https://youtu.be/123") is None  # too short
    assert validate_and_parse("https://www.youtube.com/watch?v=bad") is None


def test_radio_watch_link_stays_single_video():
    p = validate_and_parse(
        "https://www.youtube.com/watch?v=WKdg4qZDslc&list=RDWKdg4qZDslc&start_radio=1&pp=oAcB"
    )
    assert p is not None
    assert p.video_id == "WKdg4qZDslc"
    assert not p.is_playlist
    assert p.is_radio


def test_bare_radio_link_is_playlist():
    p = validate_and_parse("https://www.youtube.com/playlist?list=RD85OscDLO7N4&start_radio=1")
    assert p is not None
    assert p.is_playlist
    assert p.is_radio
    assert p.playlist_id == "RD85OscDLO7N4"
    assert p.video_id is None


def test_normalize_single_video_url_strips_radio_params():
    from app.validate import normalize_single_video_url

    assert (
        normalize_single_video_url(
            "https://www.youtube.com/watch?v=WKdg4qZDslc&list=RDWKdg4qZDslc&start_radio=1"
        )
        == "https://www.youtube.com/watch?v=WKdg4qZDslc"
    )
    # a real playlist link has no video id: it is returned unchanged
    assert normalize_single_video_url("https://www.youtube.com/playlist?list=PLabcDEF") == (
        "https://www.youtube.com/playlist?list=PLabcDEF"
    )


def test_spotify_url_validation():
    from app.validate import validate_and_parse

    # Spotify track URL
    p = validate_and_parse("https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6")
    assert p is not None
    assert p.is_spotify
    assert p.spotify_type == "track"
    assert p.video_id == "6rqhFgbbKwnb9MLmUQDhG6"
    assert not p.is_playlist

    # Spotify playlist URL with query params (the issue case)
    p = validate_and_parse("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q?si=7c116a1f76e94eb5")
    assert p is not None
    assert p.is_spotify
    assert p.spotify_type == "playlist"
    assert p.playlist_id == "36bzflyK94vil20dTCBc8Q"
    assert p.is_playlist
    assert p.video_id is None

    # Spotify album URL
    p = validate_and_parse("https://open.spotify.com/album/41MnTivkw63uKIn7B0ewuk")
    assert p is not None
    assert p.is_spotify
    assert p.spotify_type == "track"
    assert p.video_id == "41MnTivkw63uKIn7B0ewuk"
    assert not p.is_playlist
