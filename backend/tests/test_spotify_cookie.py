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


def test_settings_store_load_tolerates_utf8_bom():
    """A settings.json saved with a UTF-8 BOM (Notepad / editors) must still
    load — otherwise json.loads raises and the persisted cookie is silently
    dropped on the next start."""
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "settings.json"
        store = SettingsStore(path)
        store.save(DesktopSettings(spotify_sp_dc="BOMCOOKIE"))
        # Rewrite the file with a BOM, as Windows editors do.
        raw = path.read_bytes()
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + raw)
        loaded = store.load()
        assert loaded.spotify_sp_dc == "BOMCOOKIE"


def test_desktop_settings_default_spotify_sp_dc_empty():
    """Default DesktopSettings has empty spotify_sp_dc."""
    s = DesktopSettings()
    assert s.spotify_sp_dc == ""


def test_integration_main_endpoint_includes_spotify_sp_dc():
    """The /api/desktop/settings endpoint should return spotify_sp_dc from the desktop store.

    Uses a temp store (the real global store lives in %APPDATA% and must
    never be clobbered by tests).
    """
    import app.main as m
    from app.settings_store import SettingsStore

    with tempfile.TemporaryDirectory() as td:
        store = SettingsStore(Path(td) / "settings.json")
        store.save(DesktopSettings(spotify_sp_dc="TEST_COOKIE_VALUE"))
        orig = m.desktop_store
        m.desktop_store = store
        try:
            response = m.desktop_settings_get()
        finally:
            m.desktop_store = orig
    assert "spotify_sp_dc" in response
    assert response["spotify_sp_dc"] == "TEST_COOKIE_VALUE"


def test_media_engine_refresh_cookies_loads_spotify_sp_dc():
    """MediaEngine.refresh_cookies should load spotify_sp_dc from desktop settings."""
    import app.media as media_mod
    from app.media import MediaEngine
    from app.settings_store import SettingsStore, SettingsStore as _

    with tempfile.TemporaryDirectory() as td:
        store = SettingsStore(Path(td) / "settings.json")
        store.save(DesktopSettings(spotify_sp_dc="TEST_SPOTIFY_COOKIE"))
        orig = media_mod.desktop_store
        media_mod.desktop_store = store
        try:
            settings = Settings()
            settings.spotify_sp_dc = ""
            engine = MediaEngine(settings)
            engine.refresh_cookies()
            assert engine.settings.spotify_sp_dc == "TEST_SPOTIFY_COOKIE"
        finally:
            media_mod.desktop_store = orig


def test_apply_desktop_startup_cookies_sp_dc_alone_triggers_refresh():
    """Regression: a persisted sp_dc alone (no browser cookies) must refresh the
    engine on startup — after a restart the bundled runtime has no .env, so
    the desktop store is the only source of the Spotify cookie."""
    import app.main as m
    import app.media as media_mod
    from app.media import MediaEngine
    from app.settings_store import SettingsStore

    with tempfile.TemporaryDirectory() as td:
        store = SettingsStore(Path(td) / "settings.json")
        store.save(DesktopSettings(spotify_sp_dc="STARTUP_COOKIE", cookies_enabled=True))
        orig_m, orig_med = m.desktop_store, media_mod.desktop_store
        m.desktop_store = store
        media_mod.desktop_store = store
        try:
            settings = Settings()
            settings.spotify_sp_dc = ""
            engine = MediaEngine(settings)
            m.apply_desktop_startup_cookies(settings, engine)
            assert engine.settings.spotify_sp_dc == "STARTUP_COOKIE"
        finally:
            m.desktop_store = orig_m
            media_mod.desktop_store = orig_med


def test_apply_desktop_startup_cookies_noop_kept_env_value():
    """When the panel configured nothing, startup must not touch the .env values."""
    import app.main as m
    import app.media as media_mod
    from app.media import MediaEngine
    from app.settings_store import SettingsStore

    with tempfile.TemporaryDirectory() as td:
        store = SettingsStore(Path(td) / "settings.json")
        store.save(DesktopSettings())  # empty panel config
        orig_m, orig_med = m.desktop_store, media_mod.desktop_store
        m.desktop_store = store
        media_mod.desktop_store = store
        try:
            settings = Settings()
            settings.spotify_sp_dc = "ENV_COOKIE"
            engine = MediaEngine(settings)
            m.apply_desktop_startup_cookies(settings, engine)
            assert engine.settings.spotify_sp_dc == "ENV_COOKIE"
        finally:
            m.desktop_store = orig_m
            media_mod.desktop_store = orig_med