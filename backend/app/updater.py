"""yt-dlp self-update (Phase 4).

Strategy that works both in development and in a packaged desktop app:

1. **pip-managed yt-dlp** (the default in this project): run
   ``python -m yt_dlp -u``. This is exactly the command the yt-dlp docs
   recommend when yt-dlp is installed via pip, and it keeps the *working*
   version untouched if the update fails (pip rolls back to the old wheel on
   error).
2. **standalone binary**: if ``YTDLP_PATH`` points at an executable that is
   not the pip module, fall back to ``<bin> -u``.

The installed version is read from the imported ``yt_dlp`` module (authoritative
in dev/desktop, where the module is bundled or in the venv). A lock prevents
two concurrent updates; the last successful check is remembered in
``logs/.yt-dlp-update-check`` so the auto-update runs at most once per the
configured interval.

Nothing here ever logs credentials; only version strings and error summaries.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import yt_dlp

from .config import Settings
from .logging_setup import get_logger

log = get_logger()


@dataclass
class UpdateResult:
    ok: bool
    previous_version: str
    current_version: str
    detail: str


class YtDlpUpdater:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._lock = threading.Lock()
        self._last_check_file = settings.log_dir / ".yt-dlp-update-check"
        settings.ensure_dirs()

    # -- version ------------------------------------------------------------
    def current_version(self) -> str:
        try:
            return str(yt_dlp.version.__version__)
        except Exception:  # noqa: BLE001
            return "unknown"

    # -- where we run the update from ---------------------------------------
    def _pip_managed(self) -> bool:
        """True when yt-dlp was installed via pip (our normal setup)."""
        try:
            return os.path.abspath(os.path.dirname(yt_dlp.__file__)).startswith(
                os.path.dirname(sys.executable).lower()
            ) or "site-packages" in yt_dlp.__file__
        except Exception:  # noqa: BLE001
            return True

    def _run_update_cmd(self) -> list[str]:
        """Build the update command.

        pip-managed installs must be updated with ``pip install -U yt-dlp``:
        ``python -m yt_dlp -U`` refuses on pip installs (yt-dlp prints
        "Use that to update"), so it must not be used here.
        """
        configured = (self.settings.ytdlp_path or "").strip()
        if configured and Path(configured).exists() and not self._pip_managed():
            # Standalone binary path — update itself.
            return [configured, "-U"]
        # pip-managed (dev / desktop venv / packaged app with venv included)
        return [sys.executable, "-m", "pip", "install", "-U", "yt-dlp"]

    # -- update -------------------------------------------------------------
    def update(self, timeout: int = 300) -> UpdateResult:
        previous = self.current_version()
        if not self._lock.acquire(blocking=False):
            return UpdateResult(False, previous, previous, "update già in corso (avoid concurrent updates)")
        try:
            cmd = self._run_update_cmd()
            log.info("yt-dlp update: running %s", " ".join(cmd))
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout,
            )
            detail = (proc.stderr or proc.stdout or "").strip()
            if proc.returncode == 0:
                # Re-import fresh version by re-reading the attribute after the
                # process exits; the next process start will pick up the new
                # wheel. For the *running* process we report the version the
                # updater itself announces (it prints "Update complete!" or the
                # target version). Best-effort: re-read from module if changed.
                current = self._detect_new_version(detail) or previous
                log.info("yt-dlp update: OK (%s -> %s)", previous, current)
                self._mark_checked()
                return UpdateResult(True, previous, current, "Update riuscita.")
            log.error("yt-dlp update failed: %s", detail[:500])
            # The previous working version is untouched by a failed update.
            return UpdateResult(False, previous, previous, detail[:500] or "comando di aggiornamento fallito")
        except subprocess.TimeoutExpired:
            log.error("yt-dlp update timed out after %ss", timeout)
            return UpdateResult(False, previous, previous, f"timeout dopo {timeout}s")
        finally:
            self._lock.release()

    @staticmethod
    def _detect_new_version(update_output: str) -> str | None:
        """The ``-u`` command prints the version it moved to, e.g.
        'Updating from 2026.11.23 to 2026.12.01'. Grab the 'to' version."""
        import re

        m = re.search(r"to\s+(\S+)", update_output)
        return m.group(1) if m else None

    # -- auto-update schedule -------------------------------------------------
    def due_for_check(self) -> bool:
        """True when no check has happened yet, or the last one is older than
        the configured interval."""
        interval = max(1, self.settings.ytdlp_update_check_hours) * 3600
        if not self.settings.ytdlp_auto_update:
            return False
        try:
            ts = float(self._last_check_file.read_text().strip())
            return (time.time() - ts) >= interval
        except (OSError, ValueError):
            return True  # first start / missing marker -> run now

    def _mark_checked(self) -> None:
        try:
            self._last_check_file.write_text(str(time.time()))
        except OSError:
            log.exception("could not record yt-dlp update check timestamp")
