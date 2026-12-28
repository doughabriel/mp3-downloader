import urllib.request
import urllib.error
import re
import ssl
import json
import gzip
import io

playlist_id = "36bzflyK94vil20dTCBc8Q"
public_url = f"https://open.spotify.com/playlist/{playlist_id}"

headers = {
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

def decompress_response(response):
    content_encoding = response.headers.get('Content-Encoding', '').lower()
    data = response.read()

    if 'gzip' in content_encoding:
        try:
            buf = io.BytesIO(data)
            with gzip.GzipFile(fileobj=buf) as f:
                return f.read().decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    elif 'deflate' in content_encoding:
        try:
            return gzip.decompress(data).decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    else:
        return data.decode('utf-8', errors='ignore')

try:
    req = urllib.request.Request(public_url, headers=headers)
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        html = decompress_response(response)

    print(f"Status: {response.status}")
    print(f"Length: {len(html)}")

    # Look for all script tags
    script_matches = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    print(f"Found {len(script_matches)} script tags")

    # Look for data structures that might contain tracks
    json_patterns = [
        r'window\.__PRELOADED_STATE__\s*=\s*({.*?});',
        r'window\.__APP_STATE__\s*=\s*({.*?});',
        r'"playlist"\s*:\s*(\{.*?"tracks"\s*:\s*\{)',
        r'"tracks"\s*:\s*(\{.*?"items"\s*:\s*\[)',
        r'"entities"\s*:\s*(\{.*?\})',
        r'"data"\s*:\s*(\{.*?\})',
        r'"state"\s*:\s*(\{.*?\})',
    ]

    for pattern in json_patterns:
        try:
            matches = re.findall(pattern, html, re.DOTALL)
            for i, match in enumerate(matches):
                try:
                    # Try to parse as JSON
                    data = json.loads(match)
                    print(f"Pattern {pattern} match {i}: {json.dumps(data, indent=2)[:500]}")

                    # Look for tracks in this data
                    if isinstance(data, dict):
                        def find_tracks(obj, path=""):
                            if isinstance(obj, dict):
                                for k, v in obj.items():
                                    if k == "tracks" and isinstance(v, dict):
                                        print(f"  Found tracks at {path}.{k}: {json.dumps(v, indent=2)[:300]}")
                                        if "items" in v:
                                            print(f"  Items count: {len(v.get('items', []))}")
                                            for item in v.get("items", [])[:3]:
                                                print(f"    Item: {json.dumps(item, indent=2)[:200]}")
                                    elif isinstance(v, (dict, list)):
                                        find_tracks(v, f"{path}.{k}")
                            elif isinstance(obj, list):
                                for idx, item in enumerate(obj):
                                    find_tracks(item, f"{path}[{idx}]")

                        find_tracks(data, "root")
                except json.JSONDecodeError:
                    # Not valid JSON, maybe it's a partial
                    if 'track' in match.lower() and 'name' in match.lower():
                        print(f"Pattern {pattern} match {i} (contains track/name): {match[:200]}")
        except re.error as e:
            print(f"Invalid regex pattern: {pattern} - {e}")
            continue

    # Also look for any JSON-like strings in the HTML
    json_like = re.findall(r'({[^{}]*"tracks"[^{}]*})', html)
    for j in json_like:
        try:
            data = json.loads(j)
            print(f"Found JSON-like tracks: {json.dumps(data, indent=2)[:500]}")
        except:
            pass

    # Look for track data in meta tags or data attributes
    meta_tracks = re.findall(r'data-[^=]*="[^"]*track[^"]*"', html)
    if meta_tracks:
        print(f"Found data attributes with track: {meta_tracks[:5]}")

    # Look for React props or hydration data
    react_patterns = [
        r'data-reactroot="',
        r'data-react-helmet="',
        r'__SPOTIFY_STATE__',
        r'window\.spotify',
    ]
    for p in react_patterns:
        if p in html:
            print(f"Found {p}")

    print(f"\nFirst 5000 chars of HTML:")
    print(html[:5000])

    print(f"\nLast 5000 chars of HTML:")
    print(html[-5000:])

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()
