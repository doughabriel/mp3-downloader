"""Spotify authentication and token management using PKCE (Authorization Code flow)."""

from __future__ import annotations

import asyncio
import httpx
import secrets
import json
from pathlib import Path
from typing import Any

from .logging_setup import get_logger
from .config import Settings
from .settings_store import DesktopSettings, SettingsStore

log = get_logger()


def _code_verifier() -> str:
    """Generate a secure code verifier for PKCE (43-128 chars, base64 URL-encoded)."""
    return secrets.token_urlsafe(32)


def _code_challenge(verifier: str) -> str:
    """Create S256 code challenge from verifier (base64 URL-encoded SHA256 hash)."""
    import hashlib
    import base64

    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def _get_spotify_auth_url(
    client_id: str,
    redirect_uri: str,
    code_verifier: str,
    state: str,
) -> str:
    """Build Spotify authorization URL."""
    scope = "playlist-read-private,playlist-read-collaborative"
    return (
        f"https://accounts.spotify.com/authorize?"
        f"client_id={client_id}&"
        f"response_type=code&"
        f"redirect_uri={redirect_uri}&"
        f"scope={scope}&"
        f"code_challenge={_code_challenge(code_verifier)}&"
        f"code_challenge_method=S256&"
        f"state={state}"
    )


def _store_auth_state(state: str, verifier: str) -> None:
    """Persist code_verifier and state to a local temp file for callback handler."""
    tmpdir = Path.home() / ".mp3-downloader"
    tmpdir.mkdir(exist_ok=True)
    state_file = tmpdir / "spotify_auth_state.json"
    state_file.write_text(json.dumps({"state": state, "verifier": verifier}), encoding="utf-8")


def _load_auth_state() -> tuple[str, str] | None:
    """Load persisted state and verifier for callback processing."""
    tmpdir = Path.home() / ".mp3-downloader"
    state_file = tmpdir / "spotify_auth_state.json"
    if not state_file.exists():
        return None
    try:
        raw = json.loads(state_file.read_text(encoding="utf-8"))
        return raw["state"], raw["verifier"]
    except (OSError, json.JSONDecodeError):
        return None


def _clear_auth_state() -> None:
    """Clear persisted auth state after successful callback."""
    tmpdir = Path.home() / ".mp3-downloader"
    tmpdir.mkdir(exist_ok=True)
    (tmpdir / "spotify_auth_state.json").unlink(missing_ok=True)


def _store_spotify_token(access_token: str, token_type: str, expires_in: int) -> None:
    """Persist Spotify access token locally (expires_in seconds)."""
    store = SettingsStore()
    settings = store.load()
    settings.spotify_sp_dc = json.dumps({
        "access_token": access_token,
        "token_type": token_type,
        "expires_in": expires_in,
        "expires_at": asyncio.get_event_loop().time() + expires_in,
    })
    store.save(settings)


def _load_spotify_token() -> dict[str, Any] | None:
    """Load and validate persisted Spotify token."""
    store = SettingsStore()
    settings = store.load()
    raw = settings.spotify_sp_dc
    if not raw:
        return None

    try:
        token_data = json.loads(raw)
    except json.JSONDecodeError:
        return None

    # Check expiration
    if "expires_at" in token_data:
        if asyncio.get_event_loop().time() < token_data["expires_at"]:
            return token_data
        # Expired — clear and return None
        settings.spotify_sp_dc = ""
        store.save(settings)
        return None

    return token_data


class SpotifyAuthManager:
    """Manages local OAuth PKCE login flow for Spotify."""

    def __init__(self, settings: Settings):
        self.settings = settings

    async def start_login(self) -> dict[str, str]:
        """Initiate Spotify OAuth PKCE login and return auth URL + state."""
        state = secrets.token_urlsafe(16)
        verifier = _code_verifier()
        _store_auth_state(state, verifier)

        auth_url = _get_spotify_auth_url(
            client_id=self.settings.spotify_client_id,
            redirect_uri=self.settings.spotify_redirect_uri,
            code_verifier=verifier,
            state=state,
        )

        log.info("spotify auth: login started, state=%s, callback=Redirect", state)

        return {"auth_url": auth_url, "state": state}

    async def cancel_login(self, state: str) -> None:
        """Cancel an in-flight login (remove temporary state)."""
        _clear_auth_state()
        log.info("spotify auth: login cancelled, state=%s", state)

    async def handle_callback(self, code: str, state: str) -> dict[str, Any]:
        """Exchange code for access token via Spotify token endpoint."""
        verifier = _load_auth_state()
        if not verifier:
            return {"error": "missing_state", "message": "Auth state not found. Please start a new login."}

        stored_state, stored_verifier = verifier
        if stored_state != state:
            return {"error": "invalid_state", "message": "Invalid auth state. Try again."}

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    "https://accounts.spotify.com/api/token",
                    data={
                        "grant_type": "authorization_code",
                        "code": code,
                        "redirect_uri": self.settings.spotify_redirect_uri,
                        "client_id": self.settings.spotify_client_id,
                        "code_verifier": stored_verifier,
                    },
                    headers={"Accept": "application/json"},
                )

            if resp.status_code != 200:
                log.error("spotify auth: token endpoint failed %d %s", resp.status_code, resp.text)
                return {"error": "token_request_failed", "message": f"Spotify token request failed: {resp.status_code} {resp.text}"}

            data = resp.json()
            access_token = data.get("access_token")
            token_type = data.get("token_type", "Bearer")
            expires_in = data.get("expires_in", 3600)

            if not access_token:
                return {"error": "no_access_token", "message": "No access token in response."}

            _store_spotify_token(access_token, token_type, expires_in)
            _clear_auth_state()

            log.info("spotify auth: login successful, token=%s", access_token[:10])
            return {"access_token": access_token}

        except Exception as e:
            log.exception("spotify auth: error exchanging code for token")
            return {"error": "exchange_failed", "message": str(e)}

    async def logout(self) -> None:
        """Clear persisted Spotify token."""
        store = SettingsStore()
        settings = store.load()
        settings.spotify_sp_dc = ""
        store.save(settings)
        _clear_auth_state()
        log.info("spotify auth: logout successful")

    async def get_status(self) -> dict[str, Any]:
        """Check if user has a valid active token."""
        if not self.settings.spotify_client_id:
            return {"authenticated": False, "has_token": False, "has_client_id": False}

        token = _load_spotify_token()
        if not token:
            return {"authenticated": False, "has_token": False, "has_client_id": True}

        return {"authenticated": True, "has_token": True, "has_client_id": True}
