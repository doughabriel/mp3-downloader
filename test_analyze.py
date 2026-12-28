import asyncio
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from app.media import MediaEngine
from app.config import Settings

async def test():
    settings = Settings()
    print(f"APP_MODE: {settings.app_mode}")
    print(f"SPOTIFY_CLIENT_ID: {'SET' if settings.spotify_client_id else 'NOT SET'}")
    print(f"SPOTIFY_SP_DC: {'SET' if settings.spotify_sp_dc else 'NOT SET'} (len={len(settings.spotify_sp_dc) if settings.spotify_sp_dc else 0})")

    engine = MediaEngine(settings)
    url = "https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"

    print(f"\nAnalyzing: {url}")
    try:
        result = await engine.analyze(url)
        print(f"Result: {result}")
        print(f"Playlist items count: {len(result.get('playlist_items', []))}")
        print(f"Spotify note: {result.get('spotify_note')}")
        print(f"Manual input required: {result.get('manual_input_required')}")
        if result.get('playlist_items'):
            for i, item in enumerate(result['playlist_items'][:3]):
                print(f"  {i+1}. {item.get('title')} - {item.get('channel')}")
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test())
