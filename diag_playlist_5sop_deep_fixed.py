import urllib.request
import urllib.error
import json
import re
import ssl
import gzip
import io
import sys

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

    # Find ALL script tags and look for track data
    script_matches = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    print(f"Found {len(script_matches)} script tags")

    # Look for any JSON-like structures that might contain tracks
    json_patterns = [
        r'"tracks"[^}]*"items"',
        r'"playlist"[^}]*"tracks"',
        r'"entity"[^}]*"playlist"',
        r'"data"[^}]*"entity"',
        r'"state"[^}]*"data"',
        r'"playlistUri"[^:]*:"[^"]*"',
        r'"uri"[^:]*:"spotify:playlist:"',
        r'"name"[^:]*:"[^"]*".*?"uri"',
    ]

    for pattern in json_patterns:
        matches = re.findall(pattern, html, re.DOTALL)
        if matches:
            print(f"\nFound {len(matches)} matches for pattern: {pattern}")
            for i, match in enumerate(matches[:3]):
                # Handle Unicode encoding issue
                try:
                    print(f"  {i}: {match[:200]}")
                except UnicodeEncodeError:
                    print(f"  {i}: {match[:200].encode('ascii', errors='replace').decode('ascii')}")

    # Look for __NEXT_DATA__ specifically
    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if next_data_match:
        next_data = json.loads(next_data_match.group(1))
        print(f"\n=== FULL NEXT_DATA STRUCTURE ===")

        # Deep dive into the data structure
        def inspect(obj, path="root", depth=0):
            if depth > 6:
                return
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, dict):
                        if len(v) > 0:
                            print("  " * depth + f"{path}.{k} (dict, {len(v)} keys)")
                            inspect(v, f"{path}.{k}", depth + 1)
                        else:
                            print("  " * depth + f"{path}.{k} (empty dict)")
                    elif isinstance(v, list):
                        print("  " * depth + f"{path}.{k} (list, {len(v)} items)")
                        if v and isinstance(v[0], dict):
                            print("  " * (depth + 1) + f"  first item keys: {list(v[0].keys())}")
                    else:
                        val = str(v)
                        if len(val) > 100:
                            val = val[:100] + "..."
                        # Handle Unicode encoding for console output
                        try:
                            print("  " * depth + f"{path}.{k} = {val}")
                        except UnicodeEncodeError:
                            print("  " * depth + f"{path}.{k} = {val.encode('ascii', errors='replace').decode('ascii')}")
            elif isinstance(obj, list) and obj:
                if isinstance(obj[0], dict):
                    print("  " * depth + f"{path}[0] keys: {list(obj[0].keys())}")

        inspect(next_data)

        # Look specifically for tracks in various locations
        print(f"\n=== SPECIFIC TRACK SEARCH ===")

        # Check various possible paths
        paths = [
            ("props.pageProps.state.data.entity.playlist.tracks", lambda d: d.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {})),
            ("props.pageProps.state.data.entity.playlist.tracks.items", lambda d: d.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('tracks', {}).get('items', [])),
            ("props.pageProps.state.data.entity.playlist.trackList", lambda d: d.get('props', {}).get('pageProps', {}).get('state', {}).get('data', {}).get('entity', {}).get('playlist', {}).get('trackList', [])),
        ]

        for path_desc, getter in paths:
            try:
                result = getter(next_data)
                if result:
                    print(f"{path_desc}: {type(result)} with {len(result) if hasattr(result, '__len__') else 'N/A'} items")
                    if isinstance(result, list) and result:
                        print(f"  First item: {json.dumps(result[0], indent=2)[:300]}")
                    elif isinstance(result, dict) and result:
                        print(f"  Keys: {list(result.keys())}")
                else:
                    print(f"{path_desc}: None or empty")
            except Exception as e:
                print(f"{path_desc}: Error {e}")

    else:
        print("No __NEXT_DATA__ found")

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()