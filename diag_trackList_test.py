import urllib.request
import urllib.error
import json
import re
import ssl
import gzip
import io

playlist_id = "5sopFyNQaJYfJHMYmE1GJK"
EMBED_URL = f"https://open.spotify.com/embed/playlist/{playlist_id}"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "max-age=0",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def decompress(resp):
    data = resp.read()
    enc = resp.headers.get('Content-Encoding', '').lower()
    if 'gzip' in enc:
        try:
            buf = io.BytesIO(data)
            with gzip.GzipFile(fileobj=buf) as f:
                return f.read().decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    elif 'deflate' in enc:
        try:
            return gzip.decompress(data).decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    else:
        return data.decode('utf-8', errors='ignore')

req = urllib.request.Request(EMBED_URL, headers=HEADERS)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
        html = decompress(resp)
    print(f"Status: {resp.status}, Length: {len(html)}")

    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if next_data_match:
        next_data = json.loads(next_data_match.group(1))

        # Print the full path to trackList from the deep diagnostic
        entity = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {})
        print(f"Entity keys: {list(entity.keys())}")
        playlist = entity.get('playlist', {})
        print(f"Playlist keys: {list(playlist.keys())}")
        print(f"trackList in playlist: {playlist.get('trackList', 'NOT FOUND')}")
        # The deep diagnostic showed trackList at entity level, not playlist level
        trackList = entity.get('trackList', 'NOT FOUND')
        print(f"trackList in entity: {trackList if trackList != 'NOT FOUND' else 'NOT FOUND'}")
        if trackList != 'NOT FOUND':
            print(f"trackList length: {len(trackList)}")
            print(f"First trackList item: {json.dumps(trackList[0], indent=2)[:300]}")

            # Test the extraction logic
            all_tracks = []
            for item in trackList[:3]:  # Just first 3 for testing
                track = item.get('track', item)
                print(f"  track: {json.dumps(track, indent=2)[:300]}")
                if not track or track.get('is_local', False):
                    print("  skipping local track")
                    continue

                spotify_id = track.get('id') or track.get('uri', '').replace('spotify:track:', '')
                title = track.get('name', '') or track.get('title', '')

                # Handle artist extraction - old format has artists array, new format has subtitle
                artist = ''
                if track.get('artists'):
                    artists = track.get('artists', [])
                    artist = ', '.join(a.get('name', '') for a in artists)
                elif track.get('subtitle'):
                    # New format: subtitle contains artist name
                    artist = track.get('subtitle', '').strip()

                print(f"  spotify_id: {spotify_id}")
                print(f"  title: {title}")
                print(f"  artist: {artist}")
                print(f"  duration_ms: {track.get('duration_ms')}")

    else:
        print("No __NEXT_DATA__ found")

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()