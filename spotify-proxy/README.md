# Spotify Proxy — TuneMyMusic-style playlist extraction

## Overview
Minimalist server-side proxy that:
1. Uses Spotify **Client Credentials** flow (no user auth, no `sp_dc` cookie)
2. Exposes `GET /playlist/{playlist_id}` with full pagination (`limit=100`, `offset`)
3. Returns normalized track data with real per-track cover art, album, year, artist
4. Zero client-side secrets — only `SPOTIFY_CLIENT_ID`/`SECRET` in server env
5. Deployable anywhere (Cloudflare Workers, Render, Railway, Fly.io, etc.)

---

## 🔒 Security hardening (production-ready)

| Protection | Implementation |
|------------|----------------|
| **Secrets & logging** | Reads `SPOTIFY_CLIENT_ID`/`SECRET` **exclusively** from env; fails fast on start if missing. **Zero** logging of credentials, `Authorization` headers, tokens, or full stacktraces. |
| **Input validation** | `playlist_id` regex `^[A-Za-z0-9]{22}$` (Spotify base62) before any HTTP call. No arbitrary URLs accepted. |
| **Rate limiting** | Per-IP: **20 req/min**, **max 2 concurrent**. Uses `X-Forwarded-For` / `X-Real-IP` behind proxies. Returns `429` with `Retry-After`. |
| **Pagination ceiling** | Max **3000 tracks/playlist** (safety cap). |
| **HTTP timeouts** | 15s total, 5s connect on all Spotify calls. |
| **Health endpoint** | `GET /health` — lightweight, no Spotify calls. |
| **Cache** | In-memory LRU: max **100 playlists**, TTL **1h** (configurable). |
| **Token caching** | Client Credentials token cached until expiry (avoid per-request auth). |
| **Hardening** | `/docs`, `/redoc`, `/openapi.json` disabled. CORS restricted to `GET`. `Cache-Control` headers on responses. |

---

## 🚀 Deploy options

### 1. **Render (Free tier recommended)**
1. Create **New Web Service** → Connect GitHub repo → Select `spotify-proxy/`
2. Build Command: `pip install -r requirements.txt`
3. Start Command: `uvicorn src.main:app --host 0.0.0.0 --port $PORT`
4. **Environment Variables** (under Environment):
   - `SPOTIFY_CLIENT_ID` = your Spotify App Client ID
   - `SPOTIFY_CLIENT_SECRET` = your Spotify App Client Secret
   - `RATE_LIMIT_PER_MIN` = 20 (optional)
   - `CACHE_TTL` = 3600 (optional, seconds)
   - `MAX_CACHE_ENTRIES` = 100 (optional)
5. Deploy → Render provides HTTPS URL automatically

### 2. **Railway**
1. New Project → Deploy from GitHub
2. Add same env vars above
3. Railway auto-detects `requirements.txt`

### 3. **Fly.io**
```bash
fly launch --no-deploy
fly secrets set SPOTIFY_CLIENT_ID=... SPOTIFY_CLIENT_SECRET=...
fly deploy
```

### 4. **Cloudflare Workers** (alternative)
```bash
npm install -g wrangler
wrangler init spotify-proxy --site
wrangler secret put SPOTIFY_CLIENT_ID
wrangler secret put SPOTIFY_CLIENT_SECRET
wrangler publish
```

---

## 📡 API contract

### `GET /playlist/{playlist_id}`
```http
GET https://your-proxy.render.com/playlist/5sopFyNQaJYfJHMYmE1GJK
```

#### Response (200)
```json
{
  "playlist_id": "5sopFyNQaJYfJHMYmE1GJK",
  "playlist_title": "Real playlist name",
  "playlist_cover_url": "https://mosaic.scdn.co/640/...",
  "playlist_total": 1086,
  "tracks": [
    {
      "spotify_id": "6XGTiyf1MJtt42g2v5f85Z",
      "title": "Adevarul Doare",
      "artist": "Nicolae Guta",
      "album": "Romanian Hituri 2024",
      "album_cover_url": "https://i.scdn.co/image/ab67616d0000b273...",
      "duration_ms": 251834,
      "track_number": 1,
      "year": 2024,
      "is_local": false
    }
    // ... up to total
  ]
}
```

#### Headers
- `Cache-Control: public, max-age=3600`
- `X-Cache: HIT` or `MISS`

#### Response (400/404/429/500) — generic error only
```json
{
  "error": "Invalid playlist ID format"
}
```

---

## 🛠️ Integration con mp3-downloader

### 1. Imposta l'URL del proxy
```env
# .env file (desktop build) o variabili di sistema
SPOTIFY_PROXY_URL=https://spotify-proxy.tuo-dominio.com
```

### 2. Il backend lo usa automaticamente
- `backend/app/media.py` → `_extract_spotify_playlist_tracks_public` chiama prima il proxy
- Se proxy **200 + tracks** → usa quelli (copertine per traccia, album, anno)
- Se proxy **fallisce** (403/500/timeout) → fallback su embed pubblico (100 tracce max)

---

## 🧪 Test locale
```bash
pip install -r requirements.txt
uvicorn src.main:app --host 0.0.0.0 --port 8000
curl http://localhost:8000/health
curl http://localhost:8000/playlist/5sopFyNQaJYfJHMYmE1GJK
```

---

## 📁 File structure
```
spotify-proxy/
├── src/main.py          # FastAPI app with all security hardening
├── requirements.txt     # fastapi, uvicorn, httpx
├── .gitignore           # excludes .env, __pycache__, node_modules
└── README.md            # this file
```

---

**Nota:** le credenziali Spotify **mai** vengono esposte al frontend. Il proxy è l'unico a conoscere `SPOTIFY_CLIENT_ID`/`SECRET`. L'app desktop si connette solo all'URL pubblico del proxy.