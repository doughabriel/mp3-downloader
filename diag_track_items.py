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

    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if next_data_match:
        next_data = json.loads(next_data_match.group(1))

        # Get the track list
        track_list = next_data.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('trackList', [])
        print(f"Total tracks in trackList: {len(track_list)}")

        # Show first 5 tracks
        for i, track in enumerate(track_list[:5]):
            print(f"\nTrack {i+1}:")
            print(f"  uri: {track.get('uri')}")
            print(f"  title: {track.get('title')}")
            print(f"  subtitle: {track.get('subtitle')}")
            print(f"  duration: {track.get('duration')} ms")
            print(f"  isPlayable: {track.get('isPlayable')}")
            print(f"  audioPreview: {track.get('audioPreview', {}).get('uri') if track.get('audioPreview') else None}")

        # Check if we can extract artist from subtitle (usually "Artist Name")
        print(f"\n=== ARTIST EXTRACTION FROM SUBTITLE ===")
        for track in track_list[:10]:
            subtitle = track.get('subtitle', '')
            if subtitle:
                print(f"  '{track.get('title')}' -> '{subtitle}'")

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()