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
    """Regression: a Spotify playlist URL without cookies when extraction fails returns
    playlist_items = [] and a clear, user-friendly note."""
    import asyncio
    with patch.object(engine.settings, 'spotify_sp_dc', ''), \
         patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
         patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None), \
         patch.object(engine, '_run_extract', side_effect=AssertionError("yt-dlp must not be called for a cookie-less Spotify playlist")):
        result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"))

    assert result["kind"] == "playlist"
    assert result["playlist_count"] == 0
    assert result["playlist_items"] == []
    assert "Impossibile leggere questa playlist Spotify" in result["spotify_note"]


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


def test_analyze_spotify_playlist_blocked_returns_empty_and_clean_note(engine):
    """Regression: Spotify playlist inaccessible -> playlist_items == [],
    0 tracks, clean honest note with no technical jargon."""
    import asyncio

    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "test_playlist_id"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info') as mock_info:
            mock_info.return_value = {"type": "playlist", "spotify_id": "test_playlist_id", "title": "Test Playlist"}

            engine.cookies.enabled = False
            with patch.object(engine.settings, 'spotify_sp_dc', 'dummy_sp_dc'), \
                 patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, True)), \
                 patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=None):

                result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/test_playlist_id"))

                assert result["kind"] == "playlist"
                assert result["playlist_count"] == 0
                assert result["playlist_items"] == []
                assert "Impossibile leggere questa playlist Spotify" in result["spotify_note"]
                assert "sp_dc" not in result["spotify_note"]
                assert "WAF" not in result["spotify_note"]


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


def test_analyze_spotify_playlist_real_tracks_populated(engine):
    """Real tracks from embed/public/API -> playlist_items populated correctly."""
    import asyncio

    fake_tracks = [
        {"spotify_id": "sp_a", "title": "Track One", "artist": "Artist One",
         "album": "Album One", "duration_seconds": 180,
         "thumbnail_url": "https://i.scdn.co/image/a",
         "video_id": "vid123", "url": "https://www.youtube.com/watch?v=vid123"},
        {"spotify_id": "sp_b", "title": "Track Two", "artist": "Artist Two",
         "album": "Album Two", "duration_seconds": 210,
         "thumbnail_url": "https://i.scdn.co/image/b",
         "video_id": "vid456", "url": "https://www.youtube.com/watch?v=vid456"},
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
             patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
             patch.object(engine, '_extract_spotify_playlist_tracks_public', return_value=fake_tracks) as mock_public:

            result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"))

            mock_public.assert_called_once_with("36bzflyK94vil20dTCBc8Q", "dough")

            assert result["kind"] == "playlist"
            assert result["playlist_title"] == "dough"
            assert len(result["playlist_items"]) == 2
            assert result["playlist_count"] == 2
            first = result["playlist_items"][0]
            assert first["video_id"] == "vid123"
            assert first["title"] == "Track One"
            assert first["channel"] == "Artist One"
            assert first["duration_seconds"] == 180
            assert result.get("spotify_note") is None


def test_analyze_spotify_playlist_trackList_format(engine):
    """Regression test for playlist 5sopFyNQaJYfJHMYmE1GJK: trackList format with title/subtitle."""
    import asyncio

    # Real trackList structure from the diagnostic (100 items) - processed format
    fake_tracks = [
        {
            "spotify_id": "sp_1",
            "title": "Track One",
            "artist": "Artist One",
            "album": "Album One",
            "duration_seconds": 180,
            "thumbnail_url": "https://i.scdn.co/image/a",
            "video_id": "vid123",
            "url": "https://www.youtube.com/watch?v=vid123"
        },
        {
            "spotify_id": "sp_2",
            "title": "Track Two",
            "artist": "Artist Two",
            "album": "Album Two",
            "duration_seconds": 210,
            "thumbnail_url": "https://i.scdn.co/image/b",
            "video_id": "vid456",
            "url": "https://www.youtube.com/watch?v=vid456"
        },
        {
            "spotify_id": "sp_3",
            "title": "Track Three",
            "artist": "Artist Three",
            "album": "Album Three",
            "duration_seconds": 240,
            "thumbnail_url": "https://i.scdn.co/image/c",
            "video_id": "vid789",
            "url": "https://www.youtube.com/watch?v=vid789"
        }
    ]

    with patch('app.validate.validate_and_parse') as mock_validate:
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "5sopFyNQaJYfJHMYmE1GJK"
        mock_validate.return_value = mock_url

        with patch('app.media._extract_spotify_playlist_info',
                   return_value={"type": "playlist", "spotify_id": "5sopFyNQaJYfJHMYmE1GJK", "title": "💜"}), \
             patch('app.media._fetch_spotify_playlist_title', return_value="💜"), \
             patch.object(engine.settings, 'spotify_sp_dc', ''), \
             patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(fake_tracks, False)):

            result = asyncio.run(engine.analyze("https://open.spotify.com/playlist/5sopFyNQaJYfJHMYmE1GJK"))

            assert result["kind"] == "playlist"
            assert result["playlist_title"] == "💜"
            assert len(result["playlist_items"]) == 3
            assert result["playlist_count"] == 3

            # Check first track
            first = result["playlist_items"][0]
            assert first["video_id"] == "vid123"
            assert first["title"] == "Track One"
            assert first["channel"] == "Artist One"
            assert first["duration_seconds"] == 180

            # Check second track
            second = result["playlist_items"][1]
            assert second["video_id"] == "vid456"
            assert second["title"] == "Track Two"
            assert second["channel"] == "Artist Two"
            assert second["duration_seconds"] == 210

            # Check third track
            third = result["playlist_items"][2]
            assert third["video_id"] == "vid789"
            assert third["title"] == "Track Three"
            assert third["channel"] == "Artist Three"
            assert third["duration_seconds"] == 240

            assert result.get("spotify_note") is None


def test_analyze_spotify_playlist_100_tracks_no_youtube_search(engine):
    """Regression (5sopFyNQaJYfJHMYmE1GJK hang): a large entity.trackList must
    parse instantly during analyze() WITHOUT any yt-dlp YouTube search, so the
    60s wait_for can still fire and the UI never stays stuck on 'Analyzing'."""
    import asyncio
    import json as _json

    n = 100
    track_list = [
        {"track": {"id": f"sp_{i}", "name": f"Track {i}", "artists": [{"name": f"Artist {i}"}],
                   "album": {"name": "Al", "images": [{"url": f"https://i.scdn.co/{i}.jpg", "width": 300, "height": 300}]},
                   "duration_ms": 180000, "is_local": False}}
        for i in range(n)
    ]
    next_data = {"props": {"pageProps": {"state": {"data": {"entity": {"trackList": track_list}}}}}}
    html = f'<script id="__NEXT_DATA__" type="application/json">{_json.dumps(next_data)}</script>'.encode()

    fake_resp = MagicMock()
    fake_resp.read.return_value = html
    fake_resp.__enter__.return_value = fake_resp

    with patch('app.validate.validate_and_parse') as mock_validate, \
         patch('app.media._extract_spotify_playlist_info',
               return_value={"type": "playlist", "spotify_id": "5sopFyNQaJYfJHMYmE1GJK", "title": "💜"}), \
         patch('app.media._fetch_spotify_playlist_title', return_value="💜"), \
         patch.object(engine.settings, 'spotify_sp_dc', ''), \
         patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
         patch.object(engine, '_search_youtube_for_spotify_track',
                      side_effect=AssertionError("preview must never run YouTube searches per track")), \
         patch('app.media.urllib.request.urlopen', return_value=fake_resp):
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "5sopFyNQaJYfJHMYmE1GJK"
        mock_validate.return_value = mock_url

        result = asyncio.run(asyncio.wait_for(engine.analyze("https://open.spotify.com/playlist/5sopFyNQaJYfJHMYmE1GJK"), timeout=30))

    assert result["kind"] == "playlist"
    assert result["playlist_count"] == n
    assert len(result["playlist_items"]) == n
    assert result["playlist_items"][0]["title"] == "Track 0"
    assert result["playlist_items"][0]["video_id"] is None  # lazy match at convert time


def test_analyze_spotify_playlist_embed_network_error_no_crash(engine):
    """Regression: all Spotify public sources unreachable -> analyze() returns
    the clean empty-playlist payload (never hangs, never raises)."""
    import asyncio
    import urllib.error

    with patch('app.validate.validate_and_parse') as mock_validate, \
         patch('app.media._extract_spotify_playlist_info',
               return_value={"type": "playlist", "spotify_id": "5sopFyNQaJYfJHMYmE1GJK", "title": "💜"}), \
         patch('app.media._fetch_spotify_playlist_title', return_value=None), \
         patch.object(engine.settings, 'spotify_sp_dc', ''), \
         patch.object(engine, '_extract_spotify_playlist_tracks', return_value=(None, False)), \
         patch.object(engine, '_search_youtube_for_spotify_track',
                      side_effect=AssertionError("no YouTube search allowed on the error path")), \
         patch('app.media.urllib.request.urlopen', side_effect=urllib.error.URLError("WAF 403")):
        mock_url = MagicMock()
        mock_url.is_spotify = True
        mock_url.spotify_type = "playlist"
        mock_url.playlist_id = "5sopFyNQaJYfJHMYmE1GJK"
        mock_validate.return_value = mock_url

        result = asyncio.run(asyncio.wait_for(engine.analyze("https://open.spotify.com/playlist/5sopFyNQaJYfJHMYmE1GJK"), timeout=30))

    assert result["kind"] == "playlist"
    assert result["playlist_items"] == []
    assert result["manual_input_required"] is False


def test_analyze_spotify_timeout_branch_returns_network_error(engine):
    """Regression: when the 60s cap fires, analyze() raises a clean
    MediaError NETWORK — it must never hang or leak a raw TimeoutError
    (the UI 'Analyzing' freeze the user saw on the old 0ff33ce7 build)."""
    import asyncio
    from app import media as media_mod

    async def instant_timeout(coro, timeout=None):
        coro.close()
        raise asyncio.TimeoutError()

    with patch.object(media_mod.asyncio, "wait_for", instant_timeout), \
         pytest.raises(MediaError) as ei:
        asyncio.run(engine.analyze("https://open.spotify.com/playlist/5sopFyNQaJYfJHMYmE1GJK"))

    assert ei.value.code == ErrorCode.NETWORK


def test_build_dest_name_artist_title_format(engine):
    """Output file name must be 'Artista - Titolo' (sanitized) when the artist
    is known, and plain title when it isn't."""
    assert engine._build_dest_name("Adevarul Doare", "Nicolae Guta", True) == "Nicolae Guta - Adevarul Doare"
    assert engine._build_dest_name("Song", "", True) == "Song"
    assert engine._build_dest_name("a<b", "X", True) == "X - a b"
    assert engine._build_dest_name("", "", True) == "unknown"


def test_extract_year_from_info(engine):
    """ID3 year tag: 4-digit year from yt-dlp upload_date, '' when absent."""
    assert engine._extract_year({"upload_date": "20200403"}) == "2020"
    assert engine._extract_year({"upload_date": "2020-04-03"}) == "2020"
    assert engine._extract_year({}) == ""
    assert engine._extract_year(None) == ""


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