"""Admin authentication (Phase 4).

The admin area and the admin-only API endpoints are protected by a PIN that
is configured in ``.env`` (``ADMIN_PIN``). Security model:

* The PIN is only meaningful in private modes (``local`` / ``desktop``). In
  public ``web`` mode the admin area is disabled entirely — we never expose
  local settings or paths on a public server.
* When the app runs in a private mode but no PIN is configured, access is
  **denied** (fail-safe) rather than left open.
* The check is applied to the *API endpoints*, not just the UI page, so an
  attacker cannot bypass the UI and call the admin API directly.

Nothing here logs the PIN.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from .config import Settings
from .logging_setup import get_logger

log = get_logger()


def _constant_time_equals(a: str, b: str) -> bool:
    """Compare secrets without leaking timing information."""
    if not a or not b:
        return False
    return hmac.compare_digest(hashlib.sha256(a.encode()).digest(),
                               hashlib.sha256(b.encode()).digest())


class AdminAuth:
    """Wraps the Settings PIN and answers "is this request authorised?"."""

    def __init__(self, settings: Settings):
        self.settings = settings
        # In-memory one-time token store, keyed by random token -> expiry.
        self._tokens: dict[str, float] = {}
        self._lock = __import__("threading").Lock()

    # -- policy -------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return self.settings.admin_auth_enabled

    @property
    def has_pin(self) -> bool:
        return bool(self.settings.admin_pin)

    def is_configured(self) -> bool:
        """The admin area is usable only when it is enabled AND a PIN exists."""
        return self.enabled and self.has_pin

    # -- checks -------------------------------------------------------------
    def verify_pin(self, pin: str) -> bool:
        if not self.is_configured():
            return False
        return _constant_time_equals(pin or "", self.settings.admin_pin)

    def issue_token(self, ttl_seconds: int = 3600) -> str | None:
        """Return a short-lived token valid for one admin session."""
        if not self.is_configured():
            return None
        import secrets

        token = secrets.token_urlsafe(32)
        with self._lock:
            self._tokens[token] = time.time() + ttl_seconds
            self._purge_locked()
        log.info("admin: issued session token (ttl=%ds)", ttl_seconds)
        return token

    def verify_token(self, token: str) -> bool:
        if not self.is_configured() or not token:
            return False
        with self._lock:
            exp = self._tokens.get(token)
            if exp is None or time.time() > exp:
                self._purge_locked()
                return False
            return True

    def _purge_locked(self) -> None:
        now = time.time()
        for k in [k for k, v in self._tokens.items() if now > v]:
            del self._tokens[k]

    # -- FastAPI dependency --------------------------------------------------
    def require_access(self, request: Any) -> None:
        """Dependency to gate admin endpoints. Raises 403 unless authorised.

        Accepts either ``?pin=...`` (verified against the configured PIN) or
        an ``Authorization: Bearer <token>`` issued by :meth:`issue_token`.
        """
        if not self.is_configured():
            from fastapi import HTTPException, status

            log.warning("admin access attempted but not configured/enabled (mode=%s)",
                        self.settings.app_mode)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="admin_not_configured",
            )
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            if self.verify_token(auth[7:]):
                return
            raise HTTPException(status_code=403, detail="admin_invalid_token")
        pin = request.query_params.get("pin", "")
        if self.verify_pin(pin):
            return
        raise HTTPException(status_code=403, detail="admin_invalid_pin")
