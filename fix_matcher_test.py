import sys, os
sys.path.insert(0, "C:/Users/gabri/Documents/projects/mp3-downloader/backend")
os.environ.setdefault("APP_MODE","desktop")
from app.media import MediaEngine
from app.config import Settings
import yt_dlp

class FixedMediaEngine(MediaEngine):
    def _search_youtube_for_spotify_track(self, query):
        try:
            # FIX: add ytsearch5: prefix so yt-dlp doesn't treat query as invalid URL
            search_url = f"ytsearch5:{query}"
            opts = {'quiet': True, 'extract_flat': True, 'skip_download': True,
                    'default_search': 'ytsearch', 'socket_timeout': 10, 'retries': 2}
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(search_url, download=False) or {}
                entries = info.get('entries') or []
                if entries:
                    return entries[0].get('id')
        except Exception as e:
            print(f"FAIL: {e}")
        return None

e = FixedMediaEngine(Settings())
q = "Blinding Lights The Weeknd"
vid = e._search_youtube_for_spotify_track(q)
print(f"query={q!r} -> video_id={vid}")
