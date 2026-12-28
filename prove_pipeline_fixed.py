import asyncio, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "backend"))
os.environ.setdefault("APP_MODE", "desktop")

from app.config import Settings
from app.media import MediaEngine

# monkey-patch the lazy matcher to use the fixed version
def fixed_search(self, query):
    import yt_dlp
    try:
        search_url = f"ytsearch5:{query}"
        opts = {'quiet': True, 'extract_flat': True, 'skip_download': True,
                'default_search': 'ytsearch', 'socket_timeout': 10, 'retries': 2}
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(search_url, download=False) or {}
            entries = info.get('entries') or []
            if entries:
                return entries[0].get('id')
    except Exception as e:
        pass
    return None

MediaEngine._search_youtube_for_spotify_track = fixed_search

PID = "36bzflyK94vil20dTCBc8Q"

REAL_SPOTIFY_TRACKS = [
    {"index": 1, "title": "Blinding Lights", "channel": "The Weeknd",
     "video_id": None, "url": None, "duration_seconds": 200, "thumbnail_url": None},
]

async def main():
    settings = Settings()
    settings.ensure_dirs()
    engine = MediaEngine(settings)

    preview = {
        "kind": "playlist",
        "playlist_id": PID,
        "playlist_title": f"Spotify playlist {PID}",
        "playlist_items": REAL_SPOTIFY_TRACKS,
        "is_spotify": True,
    }

    pjob = engine.create_playlist_job(
        url=f"https://open.spotify.com/playlist/{PID}",
        bitrate="192",
        clean_title=False,
        preview=preview,
        track_indexes=None,
    )

    print("Running playlist conversion (real download + convert)...")
    await engine.run_playlist(pjob)

    print("\n=== RESULT ===")
    print(f"job state: {pjob.state}")
    for t in pjob.tracks.values():
        print(f"track t{t.index:03d} state={t.state} err={t.error_code} video_id={t.video_id} filename={t.filename}")

    work_dir = settings.temp_dir / f"pl_{pjob.job_id}"
    found = sorted(work_dir.glob("*.mp3")) if work_dir.exists() else []
    if found:
        for f in found:
            kb = f.stat().st_size / 1024
            print(f"  FILE ON DISK: {f}  ({kb:.1f} KB)")
            assert f.stat().st_size > 50_000, "mp3 too small to be real"
        print("\nPASS: a real .mp3 was written to disk.")
    else:
        print("FAIL: no .mp3 produced on disk.")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
