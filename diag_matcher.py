import sys, os
sys.path.insert(0, "C:/Users/gabri/Documents/projects/mp3-downloader/backend")
os.environ.setdefault("APP_MODE","desktop")
from app.media import MediaEngine
from app.config import Settings
e = MediaEngine(Settings())
# isolate the lazy matcher
for q in ["Blinding Lights The Weeknd", "Blinding Lights The Weeknd official audio"]:
    vid = e._search_youtube_for_spotify_track(q)
    print(f"query={q!r} -> video_id={vid}")
