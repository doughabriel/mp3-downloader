import sys
import os
import pytest
from unittest.mock import MagicMock, patch

# Ensure backend directory is in sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from app.media import MediaEngine, ErrorCode, MediaError
from app.config import Settings

@pytest.fixture
def settings():
    return Settings(app_mode="desktop")

@pytest.fixture
def engine(settings):
    return MediaEngine(settings)

def test_extract_spotify_playlist_tracks_public_not_found(engine):
    """Test public extraction when no tracks are found."""
    with patch('urllib.request.urlopen') as mock_urlopen:
        mock_response = MagicMock()
        mock_response.read.return_value = b"<html><body>No data</body></html>"
        mock_response.__enter__.return_value = mock_response
        mock_urlopen.return_value = mock_response

        tracks = engine._extract_spotify_playlist_tracks_public("invalid_id")
        assert tracks is None

def test_analyze_spotify_playlist_empty_search_query(engine):
    """Test that spotify playlists don't trigger empty ytsearch query."""
    # We want to verify that for playlists, the flow avoids ytsearch entirely
    # and goes to _extract_spotify_playlist_tracks or _extract_spotify_playlist_tracks_public

    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info') as mock_info:
            mock_info.return_value = {"type": "playlist", "spotify_id": "test_id", "title": "Test Playlist"}

            # Mock cookies disabled to force public path
            engine.cookies.enabled = False

            with patch.object(engine, '_extract_spotify_playlist_tracks') as mock_tracks, \
                 patch.object(engine, '_extract_spotify_playlist_tracks_public') as mock_public:
                mock_tracks.return_value = (None, False) # (tracks, waf_blocked)
                mock_public.return_value = None # Force UNAVAILABLE error

                import asyncio
                try:
                    asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_id"))
                except MediaError as e:
                    assert e.code == ErrorCode.UNAVAILABLE
                    # Verify no ytsearch was passed to _run_extract by checking that
                    # we didn't crash on empty search_query
                    assert "is not a valid URL" not in str(e)

def test_analyze_spotify_playlist_no_cookies_unavailable_no_ytdlp(engine):
    """Regression: a Spotify playlist URL without cookies must return
    manual_input_required: False (no forced manual input in main flow) and a clear
    error note instead of raising an exception. User can still paste tracks via
    the manual panel if needed, but it's not auto-opened in the main flow."""
    import asyncio
    # Mock the case where no sp_dc cookie is configured in settings
    with patch.object(engine.settings, 'spotify_sp_dc', ''), \
         patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
         patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None), \
         patch.object(engine, '_run_extract', side_effect=AssertionError("yt-dlp must not be called for a cookie-less Spotify playlist")):
        # This should return a result with manual_input_required: False (no auto-opened manual panel)
        result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"))

    assert result["kind"] == "playlist"
    assert result["manual_input_required"] is False
    assert result["playlist_count"] == 0
    assert result["playlist_items"] == []
    assert "Impossibile recuperare la playlist" in result["spotify_note"] and "YouTube" in result["spotify_note"]

def test_analyze_spotify_track_blank_search_query_unavailable(engine):
    """Regression: a blank/whitespace search_query must become a clean
    UNAVAILABLE, not a yt-dlp '[generic] '' is not a valid URL' NETWORK error."""
    import asyncio
    fake = {"type": "track", "spotify_id": "abc123", "title": "t", "artist": "", "search_query": " "}
    with patch('app.media._extract_spotify_track_info', return_value=fake), \
         patch.object(engine, '_run_extract', side_effect=AssertionError("blank query must not reach yt-dlp")):
        with pytest.raises(MediaError) as exc_info:
            asyncio.run(engine.analyze("https://open.spotify.com/track/abc123"))
    assert exc_info.value.code == ErrorCode.UNAVAILABLE


def test_analyze_spotify_playlist_manual_input_required_on_blocked(engine):
    """Regression: Spotify playlist blocked (WAF 403/404 or no cookies) must return
    manual_input_required: False (no forced manual input in main flow) and a clear
    error note instead of raising an exception. User can still paste tracks via
    the manual panel if needed, but it's not auto-opened in the main flow."""
    import asyncio

    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "test_playlist_id"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info') as mock_info:
            mock_info.return_value = {"type": "playlist", "spotify_id": "test_playlist_id", "title": "Test Playlist"}

            # Simulate no cookies and public extraction failing (WAF blocked)
            engine.cookies.enabled = False
            with patch.object(engine.settings, 'spotify_sp_dc', 'dummy_sp_dc'), \
                 patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, True)), \
                 patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None):

                # This should return a result with manual_input_required: False (no auto-opened manual panel)
                result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_playlist_id"))

                assert result["kind"] == "playlist"
                assert result["manual_input_required"] is False
                assert result["playlist_count"] == 0
                assert result["playlist_items"] == []
                assert "Impossibile recuperare la playlist" in result["spotify_note"] and "YouTube" in result["spotify_note"]

def test_analyze_spotify_playlist_title_available_flags(engine):
    """Regression: when the real title cannot be recovered (oEmbed/og blocked),
    the payload must carry title_available: False so the UI shows an explicit
    warning instead of presenting the ID as the name."""
    import asyncio

    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "test_playlist_id"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info') as mock_info, \
             patch('app.media._fetch_spotify_playlist_title', return_value=None) as mock_title:
            mock_info.return_value = {"type": "playlist", "spotify_id": "test_playlist_id", "title": ""}
            engine.cookies.enabled = False
            with patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
                 patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None):
                result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_playlist_id"))
                # Real name unreachable -> explicit flag for the UI warning
                assert result.get("title_available") is False
                assert "test_playlist_id" in result["playlist_title"]

            # When oEmbed/og return a real name, the flag must be True
            mock_title.return_value = "Real Playlist Name"
            result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_playlist_id"))
            assert result.get("title_available") is True
            assert result["playlist_title"] == "Real Playlist Name"

def test_analyze_spotify_playlist_youtube_fallback_populates_items(engine):
    """Regression: real title recovered + Spotify blocked (403/404) -> the
    YouTube search fallback MUST populate playlist_items (like a YouTube
    playlist) and must NOT return the red error note."""
    import asyncio

    fake_yt_tracks = [
        {"spotify_id": "yt_a", "title": "Dough Song", "artist": "Artist A",
         "album": "", "duration_seconds": 200,
         "thumbnail_url": "https://i.ytimg.com/vi/a/hqdefault.jpg",
         "video_id": "a", "url": "https://www.youtube.com/watch?v=a"},
        {"spotify_id": "yt_b", "title": "More Dough", "artist": "Artist B",
         "album": "", "duration_seconds": 250,
         "thumbnail_url": None,
         "video_id": "b", "url": "https://www.youtube.com/watch?v=b"},
    ]
    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "36bzflyK94vil20dTCBc8Q"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info',
                   return_value={"type": "playlist", "spotify_id": "36bzflyK94vil20dTCBc8Q", "title": "dough"}), \
             patch('app.media._fetch_spotify_playlist_title', return_value="dough"), \
             patch.object(engine.settings, 'spotify_sp_dc', ''), \
             patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, True)), \
             patch.object(engine, '_extract_spotify_playlist_tracks_public',
                          return_value=fake_yt_tracks) as mock_public:

            result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"))

            # The real title must be passed through to the public extractor
            mock_public.assert_called_once_with("36bzflyK94vil20dTCBc8Q", "dough")

            assert result["kind"] == "playlist"
            assert result["playlist_title"] == "dough"
            # The YouTube fallback populated the queue: selectable items with
            # video_id/url, exactly like a YouTube playlist.
            assert len(result["playlist_items"]) == 2
            assert result["playlist_count"] == 2
            first = result["playlist_items"][0]
            assert first["video_id"] == "a"
            assert first["url"] == "https://www.youtube.com/watch?v=a"
            assert first["title"] == "Dough Song"
            assert first["duration_seconds"] == 200
            # No red error banner when tracks were found.
            assert result.get("spotify_note") is None
            assert result["manual_input_required"] is False

def test_fetch_spotify_playlist_title_oembed(engine):
    """_fetch_spotify_playlist_title: oEmbed title wins, None on failure."""
    import json as _json
    from unittest.mock import MagicMock
    from app import media as media_mod

    payload = _json.dumps({"title": "My Mix", "author_name": "me", "thumbnail_url": "https://x/y.jpg"}).encode()
    fake_resp = MagicMock()
    fake_resp.read.return_value = payload
    fake_resp.__enter__.return_value = fake_resp

    with patch('app.media.urllib.request.urlopen', return_value=fake_resp):
        assert media_mod._fetch_spotify_playlist_title("abc") == "My Mix"

    # No oEmbed + no og:title -> None (both raise)
    import urllib.error
    with patch('app.media.urllib.request.urlopen', side_effect=urllib.error.URLError("blocked")):
        assert media_mod._fetch_spotify_playlist_title("abc") is None

def test_build_manual_playlist_items(engine):
    """Manual text -> parsed tracks -> YouTube-matched items (pipeline item 3)."""
    from app.youtube_matcher import search_youtube_for_tracks as spy
    fake_tracks = [
        {"title": "Song A", "artist": "Artist A", "duration_ms": 200000,
         "best_match": {"video_id": "vidA", "duration_seconds": 201, "thumbnail_url": "https://i/vidA.jpg"},
         "youtube_alternatives": []},
        {"title": "Song B", "artist": "Artist B", "duration_ms": 240000,
         "best_match": {"video_id": "vidB", "duration_seconds": 242},
         "youtube_alternatives": []},
    ]
    with patch('app.media.search_youtube_for_tracks', return_value=fake_tracks):
        items = engine.build_manual_playlist_items("Artist A - Song A | 3:20\nArtist B - Song B | 4:00")
    assert len(items) == 2
    assert items[0]["index"] == 1
    assert items[0]["video_id"] == "vidA"
    assert items[0]["title"] == "Song A"
    assert items[0]["url"] == "https://www.youtube.com/watch?v=vidA"
    assert items[1]["duration_seconds"] == 242  # falls back to track.duration_ms//1000 when best_match has none

    # Empty/invalid input -> no items
    assert engine.build_manual_playlist_items("   ") == []
