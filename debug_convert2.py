import yt_dlp, subprocess, json, os
from pathlib import Path

url = "https://www.youtube.com/watch?v=4NRXx6U8ABQ"
outdir = Path("test_conv")
outdir.mkdir(exist_ok=True)
partial = outdir / "audio.%(ext)s"

opts = {
    "quiet": True,
    "no_warnings": True,
    "noprogress": True,
    "format": "bestaudio",
    "outtmpl": str(partial),
    "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}],
    "socket_timeout": 30,
    "retries": 3,
    "fragment_retries": 3,
    "http_headers": {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": "https://www.youtube.com/",
    },
    "ffmpeg_location": "C:/ffmpeg/bin/ffmpeg.EXE",
}

def download_sync():
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=True) or {}

try:
    info = download_sync()
    print("SUCCESS:", info.get('title'))
    final = outdir / "audio.mp3"
    if final.exists():
        print(f"File exists: {final} size={final.stat().st_size}")
    else:
        cands = [p for p in outdir.iterdir() if p.suffix == ".mp3"]
        print(f"Candidates: {cands}")
        for c in cands:
            print(f"  {c} size={c.stat().st_size}")
except Exception as e:
    print(f"ERROR: {e}")
