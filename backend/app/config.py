"""Configuration for the backend.

Values come from the environment and from an optional local ``.env`` file.
Nothing here ever exposes a secret to the frontend.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

# Load .env from the repository root if present (never committed).
# Usiamo override=True per garantire che i valori del .env sovrascrivano
# eventuali variabili d'ambiente di sistema (es. APP_MODE=web impostato a livello di sistema).
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env", override=True)


def _resolve_path(raw: str, fallback: str) -> Path:
    """Resolve a possibly-relative configured path against the project root."""
    candidate = raw or fallback
    path = Path(candidate)
    if not path.is_absolute():
        path = _PROJECT_ROOT / path
    return path


# Default CORS origins for Tauri 2 and Vite development
_DEFAULT_CORS_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]


@dataclass
class Settings:
    app_mode: str = field(default_factory=lambda: os.getenv("APP_MODE", "web"))
    backend_host: str = field(default_factory=lambda: os.getenv("BACKEND_HOST", "127.0.0.1"))
    backend_port: int = field(default_factory=lambda: int(os.getenv("BACKEND_PORT", "8000")))
    frontend_host: str = field(default_factory=lambda: os.getenv("FRONTEND_HOST", "127.0.0.1"))
    frontend_port: int = field(default_factory=lambda: int(os.getenv("FRONTEND_PORT", "5173")))
    ytdlp_path: str = field(default_factory=lambda: os.getenv("YTDLP_PATH", ""))
    ffmpeg_path: str = field(default_factory=lambda: os.getenv("FFMPEG_PATH", ""))
    temp_dir: Path = field(default_factory=lambda: _resolve_path(os.getenv("TEMP_DIR", ""), "temp"))
    download_dir: str = field(default_factory=lambda: os.getenv("DOWNLOAD_DIR", ""))
    local_download_dir: Path = field(default_factory=lambda: _resolve_path(os.getenv("LOCAL_DOWNLOAD_DIR", ""), "downloads"))
    log_dir: Path = field(default_factory=lambda: _resolve_path(os.getenv("LOG_DIR", ""), "logs"))
    max_concurrent_downloads: int = field(default_factory=lambda: int(os.getenv("MAX_CONCURRENT_DOWNLOADS", "3")))
    max_video_duration_seconds: int = field(default_factory=lambda: int(os.getenv("MAX_VIDEO_DURATION_SECONDS", "10800")))
    rate_limit_max: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_MAX", "30")))
    rate_limit_window: int = field(default_factory=lambda: int(os.getenv("RATE_LIMIT_WINDOW", "60")))
    temp_file_max_age_seconds: int = field(default_factory=lambda: int(os.getenv("TEMP_FILE_MAX_AGE_SECONDS", "300")))
    admin_pin: str = field(default_factory=lambda: os.getenv("ADMIN_PIN", ""))
    ytdlp_auto_update: bool = field(default_factory=lambda: os.getenv("YTDLP_AUTO_UPDATE", "true").lower() == "true")
    ytdlp_update_check_hours: int = field(default_factory=lambda: int(os.getenv("YTDLP_UPDATE_CHECK_HOURS", "24")))
    cors_origins: list[str] = field(default_factory=lambda: [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()])
    # Spotify Web API credentials (OAuth PKCE for user login, fallback embed for public access)
    spotify_client_id: str = field(default_factory=lambda: os.getenv("SPOTIFY_CLIENT_ID", ""))
    spotify_client_secret: str = field(default_factory=lambda: os.getenv("SPOTIFY_CLIENT_SECRET", ""))
    spotify_redirect_uri: str = field(default_factory=lambda: os.getenv("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback"))
    # Legacy proxy URL — kept only for backward compatibility; ideally empty
    spotify_proxy_url: str = field(default_factory=lambda: os.getenv("SPOTIFY_PROXY_URL", ""))

    @property
    def effective_cors_origins(self) -> list[str]:
        """Return CORS origins: explicit ones from env, or defaults for Tauri/Vite."""
        if self.cors_origins:
            return self.cors_origins
        # In desktop/local mode, always allow Tauri and local dev origins
        return _DEFAULT_CORS_ORIGINS
    # ---- Phase 4: authentication / cookies (local & desktop only) ----------
    # COOKIES_FROM_BROWSER: browser name for yt-dlp's cookies-from-browser
    #   (chrome / edge / firefox / brave / chromium / safari, or "" for disabled)
    # COOKIES_FILE: path to a Netscape-format cookies.txt ("" for disabled)
    # The two options are combined when both are set (browser first, then file).
    # These settings apply to yt-dlp's authentication, and therefore to access
    # to age-restricted or member-only content.
    # They are only loaded when APP_MODE is "local" or "desktop", and are
    # ignored in "web" (public site) mode — that's how we guarantee
    # the personal session never gets exposed on a public server.
    cookies_from_browser: str = field(default_factory=lambda: os.getenv("COOKIES_FROM_BROWSER", "").lower())
    cookies_file: str = field(default_factory=lambda: os.getenv("COOKIES_FILE", ""))
    spotify_sp_dc: str = field(default_factory=lambda: os.getenv("SPOTIFY_SP_DC", ""))

    @property
    def cookies_enabled(self) -> bool:
        """Cookies are only usable in private modes (local/desktop)."""
        return self.app_mode in ("local", "desktop")

    @property
    def admin_auth_enabled(self) -> bool:
        """Admin area + admin API endpoints require a PIN only in private
        modes; in public web mode the admin area is entirely disabled (no
        local path or settings should ever be exposed on a public server)."""
        return self.app_mode in ("local", "desktop")

    def ensure_dirs(self) -> None:
        """Create runtime directories if they do not exist yet."""
        for d in (self.temp_dir, self.local_download_dir, self.log_dir):
            d.mkdir(parents=True, exist_ok=True)
