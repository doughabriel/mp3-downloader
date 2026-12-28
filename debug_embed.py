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

raw_audio = Path("test_conv/audio.mp3")
cover = Path("test_conv/cover.jpg")
final = Path("test_conv/final.mp3")

# Extract audio
try:
    info = download_sync()
    print("Audio extracted successfully")
except Exception as e:
    print(f"Audio extraction failed: {e}")
    exit(1)

# Try cover download
import urllib.request, gzip, io
ctx = __import__('ssl').create_default_context()
ctx.check_hostname = False
ctx.verify_mode = False
headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
try:
    req = urllib.request.Request("https://i.ytimg.com/vi/4NRXx6U8ABQ/hqdefault.jpg", headers=headers)
    with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
        data = resp.read()
        if resp.headers.get('Content-Encoding','').lower() == 'gzip':
            data = gzip.GzipFile(fileobj=io.BytesIO(data)).read()
        cover.write_bytes(data)
    print("Cover downloaded")
except Exception as e:
    print(f"Cover download failed: {e}")

# Try embed metadata
cmd = [
    "C:/ffmpeg/bin/ffmpeg.EXE", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw_audio)
]
if cover.exists():
    cmd += ["-i", str(cover)]
cmd += ["-map", "0:a"]
if cover.exists():
    cmd += ["-map", "1:v", "-disposition:v:0", "attached_pic"]
cmd += [
    "-c", "copy",
    "-write_id3v2", "3",
    "-id3v2_version", "3",
    "-metadata", f"title=Blinding Lights",
    "-metadata", f"artist=The Weeknd",
]
if cover.exists():
    cmd += ["-metadata:s:v:0", "title=Album cover",
            "-metadata:s:v:0", "comment=Cover (front)"]
cmd += [str(final)]

print("Running ffmpeg:", " ".join(cmd))
proc = subprocess.run(cmd, capture_output=True, text=True)
print(f"Return code: {proc.returncode}")
if proc.returncode != 0:
    print(f"STDERR: {proc.stderr}")
print(f"Final file exists: {final.exists()} {final.stat().st_size if final.exists() else 0}")
