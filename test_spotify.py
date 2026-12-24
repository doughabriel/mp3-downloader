import sys
sys.path.insert(0, 'backend')
from app.media import MediaEngine
from app.config import Settings
import asyncio

settings = Settings(app_mode='desktop')
engine = MediaEngine(settings)

async def test_real_playlist():
    try:
        result = await engine.analyze('https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q?si=8c9e1b597535433f')
        print('Result:', result)
        if result.get('kind') == 'playlist':
            print(f'Playlist title: {result.get("playlist_title")}')
            print(f'Total tracks: {result.get("playlist_count")}')
            print(f'First 5 tracks:')
            for i, track in enumerate(result.get('playlist_items', [])[:5]):
                print(f'  {i+1}. {track.get("title")} - {track.get("channel")}')
        else:
            print('Not a playlist result')
    except Exception as e:
        print('Error:', e)
        import traceback
        traceback.print_exc()

asyncio.run(test_real_playlist())