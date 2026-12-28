"""Prove the real Spotify->YouTube->MP3 pipeline end-to-end on THIS machine.

We feed MediaEngine a playlist preview that is EXACTLY what `analyze()` would
produce when Spotify track metadata is available (title + artist, no YouTube
video_id yet). `run_playlist` then does the real work:
  lazy YouTube match -> yt-dlp download -> ffmpeg MP3 -> file on disk.
Only the "read the track list from Spotify's API" step is NOT exercised here,
because that step is blocked by Spotify's WAF on this box (sp_dc 403) — that
is the documented external limit, not a code defect.
"""
import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))
os.environ.setdefault("APP_MODE", "desktop")

from app.config import Settings          # noqa: E402
from app.media import MediaEngine        # noqa: E402

PID = "36bzflyK94vil20dTCBc8Q"

# A real Spotify track that has an obvious YouTube equivalent. This stands in
# for one row of the (WAF-blocked) Spotify track list: title+artist, no video_id.
REAL_SPOTIFY_TRACKS = [
    {"index": 1, "title": "Blinding Lights", "channel": "The Weeknd",
     "video_id": None, "url": None, "duration_seconds": 200, "thumbnail_url": None},
]


async def main() -> None:
    settings = Settings()
    settings.ensure_dirs()
    engine = MediaEngine(settings)

    # The preview shape analyze() returns for a real Spotify playlist.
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
        print(f"track t{t.index:03d} state={t.state} err={t.error_code} "
              f"video_id={t.video_id} filename={t.filename}")

    # Find the produced MP3 on disk and report its real size.
    work_dir = settings.temp_dir / f"pl_{pjob.job_id}"
    print(f"\nwork dir: {work_dir}")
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
