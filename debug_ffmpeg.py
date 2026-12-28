import sys, os
sys.path.insert(0, "C:/Users/gabri/Documents/projects/mp3-downloader/backend")
os.environ.setdefault("APP_MODE", "desktop")
from app.config import Settings
from app.media import MediaEngine

settings = Settings()
engine = MediaEngine(settings)
print(f"ffmpeg bin resolved: {engine._ffmpeg_bin}")
print(f"which ffmpeg: {os.system('which ffmpeg')}")
print(f"ffmpeg exists: {os.path.exists(engine._ffmpeg_bin)}")

# check the exact ydl opts
opts = engine._ydl_opts(settings.temp_dir)
print(f"ffmpeg_location in opts: {opts.get('ffmpeg_location')}")