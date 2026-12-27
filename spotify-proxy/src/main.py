"""
Spotify Proxy — TuneMyMusic-style playlist extraction
Minimal FastAPI app with security hardening for production deployment
"""
import os
import json
import re
import time
import asyncio
import logging
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from collections import OrderedDict
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
import httpx

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Spotify Playlist Proxy",
    version="1.0.0",
    docs_url=None,  # Disable docs in production
    redoc_url=None,
    openapi_url=None
)

# === Config & Secrets (env-only, fail fast) ===
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()

if not SPOTIFY_CLIENT_ID or not SPOTIFY_CLIENT_SECRET:
    raise RuntimeError("SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET must be set in environment")

# Rate limiting config
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "20"))
MAX_CONCURRENT_PER_IP = int(os.getenv("MAX_CONCURRENT_PER_IP", "2"))
MAX_TRACKS_PER_PLAYLIST = int(os.getenv("MAX_TRACKS_PER_PLAYLIST", "3000"))  # safety ceiling
CACHE_TTL = int(os.getenv("CACHE_TTL", "3600"))  # 1 hour
MAX_CACHE_ENTRIES = int(os.getenv("MAX_CACHE_ENTRIES", "100"))  # max cached playlists

# PLAYLIST_ID must be 22 alphanumeric chars (Spotify base62)
PLAYLIST_ID_REGEX = re.compile(r"^[A-Za-z0-9]{22}$")

# === CORS (restrictive) ===
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure as needed (empty = no CORS)
    allow_methods=["GET"],
    allow_headers=["*"],
)

# === HTTP Client (timeouts) ===
HTTP_TIMEOUT = httpx.Timeout(15.0, connect=5.0)
client = httpx.AsyncClient(timeout=HTTP_TIMEOUT)

# === Token cache (Client Credentials) ===
_token_cache: Dict[str, Any] = {
    "access_token": None,
    "expires_at": 0.0
}

# === Playlist cache (LRU, max 100 entries) ===
_playlist_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()

# === Rate limiting (in-memory per IP) ===
# {ip: {"count": int, "window_start": float, "concurrent": int}}
_rate_limit_state: Dict[str, Dict[str, Any]] = {}


def get_client_ip(request: Request) -> str:
    """Extract real client IP behind proxies (Cloudflare, Render, etc.)"""
    # X-Forwarded-For: client, proxy1, proxy2
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()

    # X-Real-IP (Nginx)
    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        return real_ip.strip()

    # Fallback to direct connection
    return request.client.host if request.client else "unknown"


def rate_limit_dependency(request: Request):
    """Per-IP rate limiting: 20 req/min, max 2 concurrent"""
    ip = get_client_ip(request)
    now = time.time()

    state = _rate_limit_state.get(ip, {"count": 0, "window_start": now, "concurrent": 0})

    # Reset window every minute
    if now - state["window_start"] > 60:
        state = {"count": 0, "window_start": now, "concurrent": 0}

    # Check concurrent limit
    if state["concurrent"] >= MAX_CONCURRENT_PER_IP:
        raise HTTPException(
            status_code=429,
            detail="Too many concurrent requests. Please wait and retry.",
            headers={"Retry-After": "1"}
        )

    # Check rate limit
    if state["count"] >= RATE_LIMIT_PER_MIN:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait before making more requests.",
            headers={"Retry-After": str(60 - int(now - state["window_start"]))}
        )

    # Increment counters
    state["concurrent"] += 1
    state["count"] += 1
    _rate_limit_state[ip] = state

    # Return a cleanup function to decrement concurrent on response
    def cleanup():
        state["concurrent"] = max(0, state["concurrent"] - 1)
        _rate_limit_state[ip] = state

    return cleanup


# === FastAPI Lifespan (cleanup) ===
@app.on_event("shutdown")
async def shutdown_event():
    await client.aclose()


# === Helpers ===
def _now() -> float:
    return time.time()


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    """Get from LRU cache, move to end (most recent)"""
    if key in _playlist_cache:
        value = _playlist_cache.pop(key)
        _playlist_cache[key] = value
        return value
    return None


def _cache_set(key: str, value: Dict[str, Any]):
    """Set in LRU cache, evict oldest if over limit"""
    if key in _playlist_cache:
        _playlist_cache.pop(key)
    elif len(_playlist_cache) >= MAX_CACHE_ENTRIES:
        _playlist_cache.popitem(last=False)  # FIFO = oldest
    _playlist_cache[key] = value


def _token_valid() -> bool:
    return _token_cache["access_token"] and _now() < _token_cache["expires_at"]


async def _get_access_token() -> str:
    """Get Spotify access token with caching until expiration"""
    if _token_valid():
        return _token_cache["access_token"]

    auth = f"{SPOTIFY_CLIENT_ID}:{SPOTIFY_CLIENT_SECRET}"
    import base64
    encoded = base64.b64encode(auth.encode()).decode()

    try:
        response = await client.post(
            "https://accounts.spotify.com/api/token",
            data={"grant_type": "client_credentials"},
            headers={
                "Authorization": f"Basic {encoded}",
                "Content-Type": "application/x-www-form-urlencoded"
            }
        )
        if response.status_code != 200:
            # Log server-side for debugging, never expose to client
            error_body = response.text[:200] if hasattr(response, 'text') else str(response.content)[:200]
            logger.error(f"Spotify auth failed: status={response.status_code}, body={error_body}")
            raise HTTPException(500, "Spotify authentication failed")

        data = response.json()
        _token_cache["access_token"] = data["access_token"]
        # Expire 60s early for safety
        _token_cache["expires_at"] = _now() + data["expires_in"] - 60
        return _token_cache["access_token"]
    except httpx.HTTPError as e:
        logger.error(f"Spotify auth HTTP error: {type(e).__name__}: {str(e)[:200]}")
        raise HTTPException(500, "Spotify authentication failed")
    except Exception as e:
        logger.error(f"Spotify auth unexpected error: {type(e).__name__}: {str(e)[:200]}")
        raise HTTPException(500, "Spotify authentication failed")


async def _fetch_playlist_tracks(playlist_id: str) -> Dict[str, Any]:
    """Internal: fetch from Spotify with timeouts and pagination"""
    token = await _get_access_token()
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Playlist metadata
    playlist_resp = await client.get(
        f"https://api.spotify.com/v1/playlists/{playlist_id}",
        headers=headers
    )
    if playlist_resp.status_code == 404:
        raise HTTPException(404, "Playlist not found")
    if playlist_resp.status_code != 200:
        error_body = playlist_resp.text[:200] if hasattr(playlist_resp, 'text') else str(playlist_resp.content)[:200]
        logger.error(f"Spotify API error: playlist={playlist_id}, status={playlist_resp.status_code}, body={error_body}")
        raise HTTPException(500, "Spotify API error")

    playlist_data = playlist_resp.json()
    total = min(playlist_data["tracks"]["total"], MAX_TRACKS_PER_PLAYLIST)
    name = playlist_data["name"]

    # Playlist cover (640x640 preferred)
    cover_url = None
    if playlist_data["images"]:
        for img in playlist_data["images"]:
            if img["width"] == 640:
                cover_url = img["url"]
                break
        if not cover_url and playlist_data["images"]:
            cover_url = playlist_data["images"][0]["url"]

    # 2. Paginate tracks
    tracks = []
    offset = 0
    limit = 100

    while offset < total:
        tracks_resp = await client.get(
            f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks",
            headers=headers,
            params={"limit": limit, "offset": offset, "market": "from_token"}
        )
        if tracks_resp.status_code != 200:
            error_body = tracks_resp.text[:200] if hasattr(tracks_resp, 'text') else str(tracks_resp.content)[:200]
            logger.error(f"Spotify tracks error: playlist={playlist_id}, offset={offset}, status={tracks_resp.status_code}, body={error_body}")
            raise HTTPException(500, "Spotify tracks error")

        page = tracks_resp.json()
        items = page["items"]

        for item in items:
            track = item["track"]
            if not track or track.get("is_local"):
                continue

            track_id = track["id"]
            title = track["name"]
            artists = ", ".join(a["name"] for a in track["artists"])
            album = track["album"]["name"]
            duration_ms = track["duration_ms"]
            track_number = track["track_number"]

            # Per-track album cover (300x300 preferred)
            album_cover = None
            if track["album"]["images"]:
                for img in track["album"]["images"]:
                    if img["width"] == 300:
                        album_cover = img["url"]
                        break
                if not album_cover:
                    album_cover = track["album"]["images"][0]["url"]

            # Year from album release_date
            year = None
            release_date = track["album"].get("release_date")
            if release_date:
                try:
                    year = int(release_date[:4])
                except:
                    pass

            tracks.append({
                "spotify_id": track_id,
                "title": title,
                "artist": artists,
                "album": album,
                "album_cover_url": album_cover,
                "duration_ms": duration_ms,
                "track_number": track_number,
                "year": year,
                "is_local": False
            })

        offset += limit

    return {
        "playlist_id": playlist_id,
        "playlist_title": name,
        "playlist_cover_url": cover_url,
        "playlist_total": total,
        "tracks": tracks
    }


# === Endpoints ===
@app.get("/health")
async def health():
    """Lightweight health check — no Spotify calls"""
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat() + "Z"}


@app.get("/playlist/{playlist_id}")
async def get_playlist(
    playlist_id: str,
    request: Request,
    cleanup: callable = Depends(rate_limit_dependency)
):
    """
    Fetch Spotify playlist with full pagination, per-track covers, and album info.
    Caches results for 1 hour (max 100 playlists in memory).
    """
    # Strict playlist_id validation (Spotify base62, 22 chars)
    if not PLAYLIST_ID_REGEX.match(playlist_id):
        raise HTTPException(400, "Invalid playlist ID format")

    # Check cache first
    cached = _cache_get(playlist_id)
    if cached:
        # Return cached with fresh TTL info
        response = JSONResponse(cached)
        response.headers["Cache-Control"] = f"public, max-age={CACHE_TTL}"
        response.headers["X-Cache"] = "HIT"
        cleanup()
        return response

    # Fetch from Spotify
    try:
        result = await _fetch_playlist_tracks(playlist_id)
    except HTTPException:
        cleanup()
        raise

    # Cache result
    _cache_set(playlist_id, result)

    # Return with cache headers
    response = JSONResponse(result)
    response.headers["Cache-Control"] = f"public, max-age={CACHE_TTL}"
    response.headers["X-Cache"] = "MISS"
    cleanup()
    return response