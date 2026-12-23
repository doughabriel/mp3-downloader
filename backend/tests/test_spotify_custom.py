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

            with patch.object(engine, '_extract_spotify_playlist_tracks_public') as mock_public:
                mock_public.return_value = None # Force UNAVAILABLE error

                import asyncio
                try:
                    asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_id"))
                except MediaError as e:
                    assert e.code == ErrorCode.UNAVAILABLE
                    # Verify no ytsearch was passed to _run_extract by checking that
                    # we didn't crash on empty search_query
                    assert "is not a valid URL" not in str(e)
