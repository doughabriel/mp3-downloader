"""FastAPI application — Phase 3 (single video + playlists, parallel queue).

Endpoints:
* GET  /api/health                     liveness, used by AVVIA.bat
* POST /api/analyze                    preview a video OR a playlist (no full download)
* POST /api/convert                    start a single-video conversion job
* POST /api/playlist/convert           start a playlist conversion job (parallel queue)
* GET  /api/jobs/{job_id}/events       SSE stream (single video and playlist jobs)
* GET  /api/jobs/{job_id}/status       current state + result (polling fallback)
* GET  /api/download/{job_id}          download a finished single MP3 (real name)
* GET  /api/playlist/{job_id}/zip      download the playlist ZIP (real name, then cleaned)
* GET  /api/playlist/{job_id}/track/{track_id}   download one finished track MP3

All URL-taking endpoints validate the input through :mod:`validate` and are
rate-limited so a single IP cannot saturate the server.
"""

from __future__ import annotations

import asyncio
import json
import time
import re
import subprocess
from collections import defaultdict, deque
from pathlib import Path

import yt_dlp
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sse_starlette.sse import EventSourceResponse
from starlette.background import BackgroundTask

from .config import Settings
from .http import content_disposition_attachment
from .logging_setup import configure_logging, get_logger
from .media import ErrorCode, Job, MediaEngine, MediaError, PlaylistJob
from .models import AnalyzeRequest, ConvertRequest, PlaylistConvertRequest, ManualPlaylistConvertRequest
from .admin import AdminAuth
from .updater import YtDlpUpdater
from .settings_store import SettingsStore, DesktopSettings

log = get_logger()


# ---------------------------------------------------------------------------
# Rate limiter — in-memory, per client IP (single instance; see Phase 4 for
# the shared-store evolution on multi-instance deployments).
# ---------------------------------------------------------------------------

class RateLimiter:
    def __init__(self, max_per_window: int, window_seconds: int):
        self.max = max(1, max_per_window)
        self.window = max(1, window_seconds)
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > self.window:
            dq.popleft()
        if len(dq) >= self.max:
            return False
        dq.append(now)
        return True


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _guard_rate_limit(request: Request, action: str) -> None:
    """Raise HTTPException(429) if the client exceeds rate limits for this action."""
    key = f"{action}:{_client_ip(request)}"
    if not rate_limiter.allow(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
        )


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="YouTube to MP3 Converter", version="0.3.0")
settings = Settings()
settings.ensure_dirs()
configure_logging(settings.log_dir)

engine = MediaEngine(settings)
rate_limiter = RateLimiter(settings.rate_limit_max, settings.rate_limit_window)
admin = AdminAuth(settings)
updater = YtDlpUpdater(settings)
desktop_store = SettingsStore()
# Load persisted desktop settings on startup so settings.download_dir is available
_ = desktop_store.load()
_reaper_task: asyncio.Task | None = None

log.info(
    "cookies: %s | admin: %s",
    engine.cookies.summary,
    "abilitato (PIN configurato)" if admin.is_configured() else "non configurato/disabilitato",
)

def apply_desktop_startup_cookies(settings_obj: Settings, engine_obj: MediaEngine) -> None:
    """Apply the persisted desktop cookie configuration on startup.

    In private modes the desktop settings panel wins over .env. A no-op
    keeps the .env values when the panel configured nothing; in particular
    a persisted ``spotify_sp_dc`` alone must trigger the refresh, or the
    cookie would only work in the session where it was saved, never after
    a restart (the bundled runtime ships no .env).
    """
    s = desktop_store.load()
    if (s.cookies_from_browser or s.cookies_file
            or not s.cookies_enabled or s.spotify_sp_dc):
        engine_obj.refresh_cookies(
            s.cookies_from_browser or None,
            s.cookies_file or None,
            enabled=True,
        )
        log.info(
            "desktop settings applied on startup: %s | sp_dc=%s",
            engine_obj.cookies.summary, "set" if s.spotify_sp_dc else "none",
        )


# Cookies configured through the desktop settings panel must be active in
# private modes without a restart: apply the persisted values on startup.
apply_desktop_startup_cookies(settings, engine)

# Purge temp directory on startup — remove any leftover files from previous sessions.
_removed = engine.reap_temp_files()
log.info("temp directory purged on startup: %d files removed", _removed)

# Always add CORS middleware with appropriate origins for Tauri 2 + Vite
# Allow all methods (including OPTIONS for preflight) and all headers
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.effective_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def _startup() -> None:
    global _reaper_task
    _reaper_task = asyncio.create_task(engine.reap_loop(interval=60))
    log.info("temp-file reaper started (max age %ss)", settings.temp_file_max_age_seconds)
    # Auto-update check (first start, then at most every N hours).
    if settings.ytdlp_auto_update and updater.due_for_check():
        asyncio.create_task(_auto_update_ytdlp())
    else:
        log.info("yt-dlp auto-update not due now (last check within interval or disabled)")


async def _auto_update_ytdlp() -> None:
    result = await asyncio.to_thread(updater.update)
    if result.ok:
        log.info("yt-dlp auto-update: %s -> %s", result.previous_version, result.current_version)
    else:
        log.warning("yt-dlp auto-update skipped/failed: %s", result.detail)


@app.on_event("shutdown")
async def _shutdown() -> None:
    global _reaper_task
    if _reaper_task is not None:
        _reaper_task.cancel()
        try:
            await _reaper_task
        except (asyncio.CancelledError, Exception):
            pass
    log.info("app stopped")


def _extract_yt_detail(msg: str) -> str:
    """Pull the human-readable YouTube/yt-dlp detail out of an error
    message, e.g. 'ERROR: [youtube] abc: YouTube said: Video unavailable'
    -> 'YouTube said: Video unavailable'. Falls back to the raw text."""
    m = re.search(r"ERROR: \[[\w:]+\] [\w-]+: ?(.*)", msg, re.DOTALL)
    detail = m.group(1) if m else msg
    detail = detail.replace("\n", " ").strip()
    return detail or msg


def _classify_exception(exc: BaseException) -> str:
    msg = str(exc).lower()
    if isinstance(exc, yt_dlp.utils.DownloadError) or "download error" in msg or "urlopen" in msg:
        # Mixes / radio lists are not directly viewable without a session:
        # surface the dedicated code so the UI can explain "use cookies".
        if "unviewable" in msg:
            return ErrorCode.MIX_UNAVAILABLE
        if "private video" in msg:
            return ErrorCode.PRIVATE
        if "deleted" in msg or "does not exist" in msg or "removed" in msg:
            return ErrorCode.DELETED
        if "unavailable" in msg:
            return ErrorCode.UNAVAILABLE
        if "geo" in msg and ("restrict" in msg or "region" in msg or "country" in msg):
            return ErrorCode.GEO_BLOCKED
        if any(k in msg for k in ("sign in", "log in", "log-in", "login", "bot check",
                                 "requires authentication", "log-in to continue")):
            return ErrorCode.SIGN_IN_REQUIRED
        if "timed out" in msg or "connection" in msg or "socket" in msg or "network" in msg:
            return ErrorCode.NETWORK
        return ErrorCode.DOWNLOAD_FAILED
    if isinstance(exc, subprocess.CalledProcessError):
        return ErrorCode.CONVERSION_FAILED
    if isinstance(exc, OSError):
        return ErrorCode.IO_ERROR
    return ErrorCode.UNKNOWN


# ---------------------------------------------------------------------------
# Health / analyze
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "mode": settings.app_mode}


@app.post("/api/analyze")
async def analyze(request: Request, payload: AnalyzeRequest) -> dict:
    _guard_rate_limit(request, "analyze")
    try:
        result = await engine.analyze(payload.url)
        return {"ok": True, "preview": result}
    except MediaError as exc:
        # Log the REAL failure detail (not just the code) so it can be
        # diagnosed from logs/app.log without opening the UI.
        log.warning("analyze failed [%s] url=%s: %s", exc.code, payload.url, exc.message)
        return JSONResponse({"ok": False, "error_code": exc.code, "error_message": exc.message})
    except Exception as exc:  # noqa: BLE001
        log.exception("analyze unexpected error")
        # Check if it's a Spotify URL issue - provide better error message
        exc_str = str(exc)
        if "Spotify" in exc_str or "spotify" in exc_str.lower():
            return JSONResponse({"ok": False, "error_code": "spotify_url", "error_message": "URL Spotify non supportata direttamente: cercare su YouTube o impostare la playlist su pubblica."})
        return JSONResponse({"ok": False, "error_code": "unknown", "error_message": exc_str[:300]})


# ---------------------------------------------------------------------------
# Convert: single video
# ---------------------------------------------------------------------------

@app.post("/api/convert")
async def convert(request: Request, payload: ConvertRequest) -> dict:
    _guard_rate_limit(request, "convert")
    try:
        # If we have a youtube_video_id (for Spotify alternatives), validate that YouTube URL instead
        # of the original Spotify URL which would fail validation
        if payload.youtube_video_id:
            youtube_url = f"https://www.youtube.com/watch?v={payload.youtube_video_id}"
            engine._validate_single(youtube_url)
        else:
            engine._validate_single(payload.url)
    except MediaError as exc:
        # A playlist URL reaching the single-video endpoint: report it, the UI
        # will switch to the playlist flow after a playlist /api/analyze.
        return JSONResponse({"ok": False, "error_code": exc.code, "error_message": exc.message})

    download_dir = payload.download_dir or ""
    youtube_video_id = payload.youtube_video_id
    job = engine.create_job(payload.url, payload.bitrate_kbps, payload.clean_title)
    asyncio.create_task(engine.run_convert(job, download_dir=download_dir, youtube_video_id=youtube_video_id))
    return {"ok": True, "job_id": job.job_id}


# ---------------------------------------------------------------------------
# Convert: playlist (parallel queue)
# ---------------------------------------------------------------------------

@app.post("/api/playlist/convert")
async def playlist_convert(request: Request, payload: PlaylistConvertRequest) -> dict:
    _guard_rate_limit(request, "playlist-convert")
    try:
        preview = await engine.analyze(payload.url)
    except MediaError as exc:
        log.warning("playlist convert blocked: analyze failed [%s] url=%s: %s",
                    exc.code, payload.url, exc.message)
        return JSONResponse({"ok": False, "error_code": exc.code, "error_message": exc.message})

    if preview.get("kind") != "playlist":
        return JSONResponse(
            {"ok": False, "error_code": "not_a_playlist", "error_message": "not_a_playlist"},
        )

    indexes = payload.track_indexes
    if indexes is not None and not indexes:
        return JSONResponse({"ok": False, "error_code": "no_tracks_selected", "error_message": "no_tracks_selected"})

    pjob = engine.create_playlist_job(
        payload.url, payload.bitrate_kbps, payload.clean_title, preview, indexes
    )
    asyncio.create_task(engine.run_playlist(pjob))
    return {"ok": True, "job_id": pjob.job_id, "tracks": len(pjob.tracks)}


@app.post("/api/playlist/convert-manual")
async def playlist_convert_manual(request: Request, payload: ManualPlaylistConvertRequest) -> dict:
    """Start a playlist job from user-pasted tracks (Spotify fallback).

    The pasted text is parsed, each track is matched to a YouTube video via the
    YouTube matching algorithm, and a normal playlist job is created from the
    resulting items. No Spotify extraction happens — the user supplies the list.
    """
    _guard_rate_limit(request, "playlist-convert")
    items = await asyncio.to_thread(
        engine.build_manual_playlist_items, payload.manual_tracks,
    )
    if not items:
        return JSONResponse(
            {"ok": False, "error_code": "no_tracks_selected",
             "error_message": "Nessuna traccia valida: incolla brani nel formato "
                              "'Artista - Titolo | 3:42', CSV o JSON."},
        )

    # Build a preview-style dict that create_playlist_job expects.
    preview = {
        "kind": "playlist",
        "playlist_id": None,
        "playlist_title": payload.playlist_title,
        "title": payload.playlist_title,
        "playlist_count": len(items),
        "playlist_items": items,
        "source_url": payload.source_url,
        "is_spotify": True,
        # Manual tracks: YouTube matching was already applied per-track above,
        # so the job downloads the matched YouTube URL directly.
    }

    pjob = engine.create_playlist_job(
        payload.source_url, payload.bitrate_kbps, payload.clean_title, preview, None
    )
    asyncio.create_task(engine.run_playlist(pjob))
    return {"ok": True, "job_id": pjob.job_id, "tracks": len(pjob.tracks)}


# ---------------------------------------------------------------------------
# SSE + status — shared by single-video and playlist jobs
# ---------------------------------------------------------------------------

def _find_job(job_id: str) -> Job | PlaylistJob | None:
    j = engine.get_job(job_id)
    if j is None:
        j = engine.get_playlist_job(job_id)
    return j


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str, request: Request) -> EventSourceResponse:
    """SSE stream for a job (single video or playlist).

    Reconnects replay the event list from the start, so the client always
    converges to the current state. The stream closes on a terminal state.
    """
    job = _find_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")

    async def event_gen():
        stream = job.stream
        snap = stream.snapshot()
        # Truncated replay: a retried playlist job's history also contains the
        # terminal events of *previous* cycles; a resubscribing client that saw
        # them would finish the panel early, mid-retry. The replay therefore
        # starts at the LAST retry marker (inclusive — it is the gate the
        # client re-arms on), so the client sees only the current cycle and
        # never stale terminals. Jobs without retries replay the full history.
        start = next((ev.index for ev in reversed(snap) if ev.payload.get("type") == "retry_start"), 0)
        for ev in snap[start:]:
            yield {"id": str(ev.index + 1), "event": ev.payload.get("type", "message"), "data": json.dumps(ev.payload)}
        seen = len(snap)
        while True:
            events = stream.snapshot()
            for ev in events[seen:]:
                yield {"id": str(ev.index + 1), "event": ev.payload.get("type", "message"), "data": json.dumps(ev.payload)}
            seen = len(events)
            if job.is_terminal():
                return
            if await request.is_disconnected():
                return
            await asyncio.sleep(0.25)

    return EventSourceResponse(event_gen())


@app.get("/api/jobs/{job_id}/status")
def job_status(job_id: str) -> dict:
    job = _find_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    body: dict = {"job_id": job_id, "state": job.state, "kind": type(job).__name__}
    if job.result:
        body["result"] = job.result
    if job.error:
        body["error"] = job.error
    if isinstance(job, PlaylistJob):
        body["tracks"] = [t.payload() for t in sorted(job.tracks.values(), key=lambda t: t.index)]
        body["summary"] = job.summary()
        body["retry_count"] = job.retry_count
    return body


# ---------------------------------------------------------------------------
# Downloads — with REAL, readable file names (RFC 6266)
# ---------------------------------------------------------------------------

@app.get("/api/download/{job_id}")
async def download(job_id: str, request: Request):
    """Web-mode download of a finished single MP3, then the temp file is deleted.

    The Content-Disposition carries both the ASCII-safe ``filename`` and the
    RFC 5987 UTF-8 ``filename*`` so every browser saves the real title, not
    a job UUID.
    """
    job = engine.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    if job.state != "done" or not job.result:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="not_ready")

    filename = job.result["filename"]
    # The file is saved to the user's download_dir (via _dedup_path), not temp_dir.
    # If download_dir is not in result (older jobs), fall back to temp_dir for compatibility.
    download_dir = job.result.get("download_dir")
    if download_dir:
        path = Path(download_dir) / filename
    else:
        work_dir = settings.temp_dir / job_id
        path = work_dir / filename
    if not path.exists():
        # Instead of 410, retry once: the file may still be landing from the
        # just-finished conversion.  Mark it active so the reaper skips it,
        # then re-check.
        engine._mark_active(path)
        if not path.exists():
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="file_gone")

    # Ensure the reaper will not delete this path while we stream it.
    engine._mark_active(path)

    def stream():
        with path.open("rb") as fh:
            while chunk := fh.read(64 * 1024):
                yield chunk

    def cleanup() -> None:
        """Runs after the response is sent (or the client disconnected), so the
        temp file is removed exactly once per download."""
        try:
            path.unlink(missing_ok=True)
            import shutil as _sh

            # Only remove the job‐specific work dir if it's completely empty
            # (no other active files inside).  This prevents the reaper from
            # deleting files that another concurrent job still needs.
            if not any(p for p in work_dir.iterdir() if p.name != filename):
                _sh.rmtree(work_dir, ignore_errors=True)
            log.info("download cleanup: removed %s", filename)
        except OSError:
            pass
        finally:
            engine._unmark_active(path)

    return StreamingResponse(
        stream(),
        media_type="audio/mpeg",
        headers={"Content-Disposition": content_disposition_attachment(filename, "song.mp3")},
        background=BackgroundTask(cleanup),
    )


@app.post("/api/playlist/{job_id}/retry")
async def playlist_retry(job_id: str) -> dict:
    """Re-run only the tracks that ended in error (one-click retry)."""
    pjob = engine.get_playlist_job(job_id)
    if pjob is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    if pjob.state == "running":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="job_running")
    failed = [t for t in pjob.tracks.values() if t.state == "error"]
    if not failed:
        return {"ok": True, "retried": 0}
    # Requeue (reset error tracks + reopen job to "running") happens
    # *synchronously*: the client resubscribes to SSE right after this
    # response, and the stream must already see a non-terminal job.
    retried = engine.requeue_failed_tracks(pjob)
    asyncio.create_task(engine.retry_failed_tracks(pjob))
    return {"ok": True, "retried": retried}


@app.get("/api/playlist/{job_id}/zip")
async def playlist_zip(job_id: str, request: Request):
    """Download the playlist ZIP (all completed tracks).

    Built on demand from the finished MP3s, delivered with the playlist's
    readable name, and the whole temp area (MP3s + ZIP + intermediates) is
    cleaned up after the transfer finishes or is interrupted.
    """
    pjob = engine.get_playlist_job(job_id)
    if pjob is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    if pjob.state != "done":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="not_ready")

    zip_path = engine.build_zip(pjob)
    if zip_path is None:
        # No completed track -> do not offer an empty ZIP.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no_completed_tracks")
    zip_name = engine.playlist_zip_name(pjob)

    pdir = settings.temp_dir / f"pl_{job_id}"

    def stream():
        with zip_path.open("rb") as fh:
            while chunk := fh.read(64 * 1024):
                yield chunk

    def cleanup() -> None:
        """After the ZIP is delivered: remove the ZIP, the MP3s and all
        intermediates for this playlist job."""
        import shutil as _sh

        try:
            zip_path.unlink(missing_ok=True)
            _sh.rmtree(pdir, ignore_errors=True)
            log.info("playlist zip cleanup: removed %s", zip_name)
        except OSError:
            pass
        finally:
            engine._unmark_active(zip_path)

    return StreamingResponse(
        stream(),
        media_type="application/zip",
        headers={"Content-Disposition": content_disposition_attachment(zip_name, "playlist.zip")},
        background=BackgroundTask(cleanup),
    )


@app.get("/api/playlist/{job_id}/track/{track_id}")
async def playlist_track_download(job_id: str, track_id: str, request: Request):
    """Download one finished track MP3 by its real (cleaned) name."""
    pjob = engine.get_playlist_job(job_id)
    if pjob is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="job_not_found")
    track = pjob.track(track_id)
    if track is None or track.state != "done" or not track.filename:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="track_not_ready")

    pdir = settings.temp_dir / f"pl_{job_id}"
    path = pdir / track.filename
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="file_gone")
    engine._mark_active(path)

    async def stream():
        with path.open("rb") as fh:
            while chunk := fh.read(64 * 1024):
                yield chunk

    # NOTE: the track file is intentionally NOT deleted here, so the playlist
    # ZIP (the recommended "download all" option) can still include every
    # completed track. Cleanup happens when the ZIP is downloaded (which
    # removes the whole playlist temp area) or by the periodic reaper.
    return StreamingResponse(
        stream(),
        media_type="audio/mpeg",
        headers={"Content-Disposition": content_disposition_attachment(track.filename, "song.mp3")},
    )


# ---------------------------------------------------------------------------
# Phase 4: Admin, log viewer, yt-dlp updater, desktop settings
# ---------------------------------------------------------------------------

@app.get("/api/admin/status")
def admin_status() -> dict:
    """Tell the UI whether the admin area is available (no secret material)."""
    return {
        "admin_enabled": settings.admin_auth_enabled,
        "configured": admin.is_configured(),
        "mode": settings.app_mode,
        "cookies_enabled": engine.cookies.enabled,
        "cookies_summary": engine.cookies.summary,
    }


@app.post("/api/admin/login")
async def admin_login(request: Request) -> dict:
    """Verify the PIN and issue a short-lived session token."""
    # Read the PIN from the JSON body (so it is not put in the query string /
    # URL bar, which would show up in server access logs).
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    pin = body.get("pin", "")
    if not admin.verify_pin(pin):
        log.warning("admin login failed")
        return JSONResponse({"ok": False, "error_code": "invalid_pin"}, status_code=401)
    token = admin.issue_token()
    log.info("admin login ok, token issued")
    return {"ok": True, "token": token}


def _require_admin(request: Request) -> None:
    """Dependency: gate every admin endpoint on the PIN or a valid token."""
    admin.require_access(request)


@app.get("/api/admin/ytdlp/status")
def admin_ytdlp_status(request: Request) -> dict:
    _require_admin(request)
    return {
        "version": updater.current_version(),
        "auto_update": settings.ytdlp_auto_update,
        "check_hours": settings.ytdlp_update_check_hours,
        "due_for_check": updater.due_for_check(),
    }


@app.post("/api/admin/ytdlp/update")
async def admin_ytdlp_update(request: Request) -> dict:
    """Manually update yt-dlp now. Reports previous/current version + result."""
    _require_admin(request)
    result = await asyncio.to_thread(updater.update)
    return {
        "ok": result.ok,
        "previous_version": result.previous_version,
        "current_version": result.current_version,
        "detail": result.detail,
    }


@app.get("/api/admin/logs")
def admin_logs(request: Request, lines: int = 500, q: str = "") -> dict:
    """Return the tail of logs/app.log, optionally filtered by substring."""
    _require_admin(request)
    log_path = settings.log_dir / "app.log"
    if not log_path.exists():
        return {"ok": True, "lines": []}
    try:
        raw = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return {"ok": False, "error_code": "io_error", "error_message": str(exc)}
    raw = raw[-max(1, min(5000, lines)):]
    if q:
        needle = q.lower()
        raw = [ln for ln in raw if needle in ln.lower()]
    return {"ok": True, "lines": raw}


# ---- Spotify OAuth PKCE (Authorization Code flow) -----------------------------

@app.post("/api/spotify/login")
async def spotify_login(request: Request) -> dict:
    """Start Spotify OAuth PKCE login flow. Returns auth URL for browser redirect."""
    auth_manager = SpotifyAuthManager(settings)
    return await auth_manager.start_login()


@app.post("/api/spotify/callback")
async def spotify_callback(request: Request) -> dict:
    """Handle Spotify OAuth callback (code + state) and exchange for token."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    code = body.get("code")
    state = body.get("state")
    if not code or not state:
        return {"error": "invalid_request", "message": "code and state required"}

    auth_manager = SpotifyAuthManager(settings)
    return await auth_manager.handle_callback(code, state)


@app.post("/api/spotify/logout")
async def spotify_logout() -> dict:
    """Clear persisted Spotify token."""
    auth_manager = SpotifyAuthManager(settings)
    await auth_manager.logout()
    return {"ok": True}


@app.get("/api/spotify/status")
async def spotify_status() -> dict:
    """Check Spotify login status (authenticated, has token, has client_id)."""
    auth_manager = SpotifyAuthManager(settings)
    return await auth_manager.get_status()


# ---- Desktop settings (persistent, local-only) -----------------------------

@app.get("/api/desktop/settings")
def desktop_settings_get() -> dict:
    s = desktop_store.load()
    return {
        "download_dir": s.download_dir,
        "cookies_from_browser": s.cookies_from_browser,
        "cookies_file": s.cookies_file,
        "default_bitrate": s.default_bitrate,
        "cookies_enabled": s.cookies_enabled,
        "spotify_sp_dc": s.spotify_sp_dc,
        "default_download_dir": DesktopSettings.default_download_dir(),
        "store_path": desktop_store.path(),
    }


@app.post("/api/desktop/settings")
async def desktop_settings_set(request: Request) -> dict:
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    s = desktop_store.load()
    s.download_dir = body.get("download_dir", s.download_dir).strip()
    s.cookies_from_browser = body.get("cookies_from_browser", s.cookies_from_browser).strip()
    s.cookies_file = body.get("cookies_file", s.cookies_file).strip()
    s.default_bitrate = body.get("default_bitrate", s.default_bitrate).strip() or "192"
    s.cookies_enabled = bool(body.get("cookies_enabled", s.cookies_enabled))
    s.spotify_sp_dc = body.get("spotify_sp_dc", s.spotify_sp_dc).strip()
    desktop_store.save(s)

    # Make the freshly-saved cookie configuration take effect immediately in
    # private modes (otherwise the engine would keep using only the .env
    # values until a restart).
    if settings.cookies_enabled:
        engine.refresh_cookies(enabled=s.cookies_enabled)

    # Verify the chosen download dir is writable; report it, never fail the
    # whole save just because the folder isn't available right now.
    writable = True
    if s.download_dir:
        from pathlib import Path as _P
        target = _P(s.download_dir).expanduser()
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".mp3downloader-writetest"
            probe.write_text("ok")
            probe.unlink(missing_ok=True)
        except OSError:
            writable = False
    log.info(
        "desktop settings saved (dir=%s writable=%s cookies=%s)",
        s.download_dir, writable, engine.cookies.summary,
    )
    return {"ok": writable, "writable": writable, "download_dir": s.download_dir}


@app.post("/api/frontend/error")
async def frontend_error_report(request: Request) -> dict:
    """Receive error reports from the frontend (analysis/download failures).
    Logs the error with URL, method, status code and body for debugging without
    exposing sensitive data in the UI.
    """
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    # Extract key fields; be defensive against missing data
    url = body.get("url", "unknown")
    method = body.get("method", "unknown")
    status = body.get("status", "unknown")
    message = body.get("message", "unknown")
    log.warning(
        "Frontend error report: url=%s method=%s status=%s message=%s",
        url, method, status, message
    )
    return {"ok": True}


# ---------------------------------------------------------------------------
# Root
# ---------------------------------------------------------------------------

@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"name": "YouTube to MP3 Converter", "docs": "/docs", "health": "/api/health"}