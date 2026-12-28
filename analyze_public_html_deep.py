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

    # Search for track-related JSON structures
    # Look for any JSON that might contain track data
    json_candidates = re.findall(r'(\{[^{}]*"name"[^{}]*"artist"[^{}]*\})', html)
    print(f"Found {len(json_candidates)} name/artist JSON candidates")
    for i, cand in enumerate(json_candidates[:5]):
        try:
            data = json.loads(cand)
            print(f"  {i}: {data}")
        except:
            pass

    # Look for arrays of tracks
    track_arrays = re.findall(r'(\[[\s\S]*?\{(?:"name"|"id")[\s\S]*?\}\]?)', html)
    print(f"Found {len(track_arrays)} track array candidates")
    for i, arr in enumerate(track_arrays[:5]):
        if len(arr) > 100:
            try:
                data = json.loads(arr)
                print(f"  Array {i}: {len(data) if isinstance(data, list) else 'not list'} items")
                if isinstance(data, list) and data:
                    print(f"    First: {data[0]}")
            except:
                pass

    # Look for specific Spotify data patterns
    patterns = [
        r'"track"[^}]*"name"',
        r'"track"[^}]*"id"',
        r'"artist"[^}]*"name"',
        r'"duration_ms"',
        r'"album"',
        r'"spotify:track:"',
        r'"spotify:album:"',
        r'"entity"',
        r'"entityId"',
    ]

    for p in patterns:
        matches = re.findall(p, html)
        if matches:
            print(f"Found {len(matches)} matches for {p}")
            if len(matches) < 10:
                for m in matches[:5]:
                    print(f"  {m[:100]}")

    # Look for __APOLLO_STATE__ or similar
    apollo_matches = re.findall(r'window\.__APOLLO_STATE__\s*=\s*({.*?});', html, re.DOTALL)
    if apollo_matches:
        print(f"Found {len(apollo_matches)} APOLLO_STATE matches")
        for i, match in enumerate(apollo_matches):
            try:
                data = json.loads(match)
                print(f"  APOLLO_STATE {i} keys: {list(data.keys())}")
                # Look for track entities
                for k, v in data.items():
                    if 'track' in k.lower() or 'playlist' in k.lower():
                        print(f"    {k}: {str(v)[:200]}")
            except:
                pass

    # Look for __INITIAL_STATE__
    initial_matches = re.findall(r'window\.__INITIAL_STATE__\s*=\s*({.*?});', html, re.DOTALL)
    if initial_matches:
        print(f"Found {len(initial_matches)} INITIAL_STATE matches")

    # Look for data in script tags
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    print(f"Found {len(scripts)} script tags")

    for i, script in enumerate(scripts):
        if 'playlist' in script.lower() and ('track' in script.lower() or 'entity' in script.lower()):
            print(f"Script {i} contains playlist/track data")
            # Look for JSON in this script
            json_in_script = re.findall(r'(\{[^{}]*"tracks"[^{}]*\})', script)
            if json_in_script:
                print(f"  Found {len(json_in_script)} JSON tracks in script")
                for j in json_in_script[:3]:
                    try:
                        data = json.loads(j)
                        print(f"    {json.dumps(data, indent=2)[:300]}")
                    except:
                        print(f"    Raw: {j[:200]}")

            # Look for arrays
            array_in_script = re.findall(r'(\[[\s\S]*?\{(?:"name"|"id")[\s\S]*?}\])', script)
            if array_in_script:
                print(f"  Found {len(array_in_script)} arrays in script")
                for j in array_in_script[:3]:
                    if len(j) > 100:
                        try:
                            data = json.loads(j)
                            print(f"    Array with {len(data) if isinstance(data, list) else '?'} items")
                            if isinstance(data, list) and data:
                                print(f"      First: {data[0]}")
                        except:
                            pass

            if len(script) < 1000:
                print(f"  Script content: {script[:500]}")

    # Look for specific Spotify React data
    react_patterns = [
        r'"spotify:playlist:',
        r'"spotify:track:',
        r'"spotify:album:',
        r'"uri":"spotify:',
        r'"resource"',
    ]

    for p in react_patterns:
        matches = re.findall(p, html)
        if matches:
            print(f"Found {len(matches)} matches for {p}")
            if len(matches) < 10:
                for m in matches[:5]:
                    print(f"  {m}")

    # Look for any JSON-like structure that might contain tracks
    # Try to find large JSON blobs
    large_json = re.findall(r'(\{(?:"[^"]*":[^{}]*){5,}\})', html)
    print(f"Found {len(large_json)} large JSON candidates")
    for i, j in enumerate(large_json[:10]):
        if len(j) > 500:
            try:
                data = json.loads(j)
                print(f"  Large JSON {i}: {json.dumps(data, indent=2)[:500]}")
            except:
                pass

    # Save HTML for manual inspection
    with open('spotify_playlist.html', 'w', encoding='utf-8') as f:
        f.write(html)
    print("\nSaved HTML to spotify_playlist.html")

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()