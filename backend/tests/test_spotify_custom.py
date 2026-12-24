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
    manual_input_required: True instead of raising an exception, allowing
    user to paste tracks manually (no fake YouTube matches)."""
    import asyncio
    engine.cookies.enabled = False
    with patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
         patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None), \
         patch.object(engine, '_run_extract', side_effect=AssertionError("yt-dlp must not be called for a cookie-less Spotify playlist")):
        # This should return a result with manual_input_required: True, not raise
        result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"))

    assert result["kind"] == "playlist"
    assert result["manual_input_required"] is True
    assert result["playlist_count"] == 0
    assert result["playlist_items"] == []
    assert "Spotify session cookie" in result["spotify_note"]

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
    manual_input_required: True instead of raising an exception, allowing user
    to paste tracks manually."""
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
            with patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
                 patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None):

                # This should return a result with manual_input_required: True, not raise
                result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_playlist_id"))

                assert result["kind"] == "playlist"
                assert result["manual_input_required"] is True
                assert result["playlist_count"] == 0
                assert result["playlist_items"] == []
                assert "Spotify session cookie" in result["spotify_note"]
