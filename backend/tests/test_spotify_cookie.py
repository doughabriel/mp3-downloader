"""Tests for Spotify session cookie handling in desktop settings."""

from app.settings_store import DesktopSettings, SettingsStore
from app.config import Settings
import tempfile
import os
import json
from pathlib import Path


def test_settings_store_roundtrip_spotify_sp_dc():
    """DesktopSettings and SettingsStore should persist spotify_sp_dc."""
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "settings.json"
        store = SettingsStore(path)

        # save
        s = DesktopSettings(
            download_dir="C:/Downloads",
            cookies_from_browser="edge",
            cookies_file="",
            default_bitrate="192",
            cookies_enabled=True,
            spotify_sp_dc="ABC123cookieVALUE",
        )
        store.save(s)

        # load
        loaded = store.load()
        assert loaded.download_dir == "C:/Downloads"
        assert loaded.cookies_from_browser == "edge"
        assert loaded.cookies_file == ""
        assert loaded.default_bitrate == "192"
        assert loaded.cookies_enabled is True
        assert loaded.spotify_sp_dc == "ABC123cookieVALUE"


def test_desktop_settings_default_spotify_sp_dc_empty():
    """Default DesktopSettings has empty spotify_sp_dc."""
    s = DesktopSettings()
    assert s.spotify_sp_dc == ""


def test_integration_main_endpoint_includes_spotify_sp_dc():
    """The /api/desktop/settings endpoint should return spotify_sp_dc from desktop store."""
    # This is tested indirectly via the existing test_phase4 tests which verify
    # the endpoint returns the full desktop settings dict. We just need to make
    # sure the backend server includes the field in the response.
    from app.main import desktop_settings_get
    from app.settings_store import desktop_store

    # Clear the desktop store first
    store = SettingsStore()
    store.save(DesktopSettings(spotify_sp_dc="TEST_COOKIE_VALUE"))

    response = desktop_settings_get()
    assert "spotify_sp_dc" in response
    assert response["spotify_sp_dc"] == "TEST_COOKIE_VALUE"

    # Cleanup
    store.save(DesktopSettings())


def test_media_engine_refresh_cookies_loads_spotify_sp_dc():
    """MediaEngine.refresh_cookies should load spotify_sp_dc from desktop settings."""
    from app.media import MediaEngine
    from app.settings_store import desktop_store

    # Setup desktop settings with spotify cookie
    desktop_store.save(DesktopSettings(spotify_sp_dc="TEST_SPOTIFY_COOKIE"))

    # Create a Settings instance with empty sp_dc
    from app.config import Settings
    settings = Settings()
    # Clear the sp_dc from settings to simulate what would happen without
    # the refresh_cookies fix
    settings.spotify_sp_dc = ""

    engine = MediaEngine(settings)
    # The engine's settings should now have the desktop store's spotify_sp_dc
    # after refresh_cookies is called
    engine.refresh_cookies()
    assert engine.settings.spotify_sp_dc == "TEST_SPOTIFY_COOKIE"

    # Cleanup
    desktop_store.save(DesktopSettings())