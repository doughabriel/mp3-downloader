import urllib.request
import urllib.error
import json
import re
import ssl
import gzip
import io

# Known public Spotify playlist (RapCaviar) to test where track data lives now
playlist_id = "37iCdX0D8nWjB909PQ1j4W"
urls = {
    "embed": f"https://open.spotify.com/embed/playlist/{playlist_id}",
    "oembed": f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}",
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def decompress(resp):
    data = resp.read()
    enc = resp.headers.get('Content-Encoding', '').lower()
    if 'gzip' in enc:
        try:
            data = gzip.decompress(data)
        except Exception:
            pass
    return data.decode('utf-8', errors='ignore')

def show_structure(obj, path="root", depth=0):
    """Print dict keys at shallow depth to locate track data."""
    if depth > 4:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, dict):
                print("  " * depth + f"{path}.{k} (dict, {len(v)} keys)")
                show_structure(v, f"{path}.{k}", depth + 1)
            elif isinstance(v, list):
                print("  " * depth + f"{path}.{k} (list, {len(v)} items)")
                if v and isinstance(v[0], dict):
                    print("  " * (depth + 1) + f"  first item keys: {list(v[0].keys())[:15]}")
            else:
                val = str(v)
                if len(val) > 60:
                    val = val[:60] + "..."
                print("  " * depth + f"{path}.{k} = {val}")
    elif isinstance(obj, list) and obj:
        if isinstance(obj[0], dict):
            print("  " * depth + f"{path}[0] keys: {list(obj[0].keys())[:15]}")

for name, url in urls.items():
    print(f"\n=== {name}: {url} ===")
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = decompress(resp)
            print(f"Status: {resp.status}, length: {len(body)}")
            if name == "oembed":
                print("JSON:", body[:500])
                continue
            m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', body, re.DOTALL)
            if m:
                nd = json.loads(m.group(1))
                print("__NEXT_DATA__ structure:")
                show_structure(nd, "root")
                # search for "tracks" anywhere
                s = json.dumps(nd)
                for kw in ["tracks", "playlist", "entity", "data", "state"]:
                    print(f"contains '{kw}':", kw in s)
            else:
                print("no __NEXT_DATA__; og tags:")
                for tag in re.findall(r'<meta property="og:(title|description)" content="([^"]*)"', body):
                    print(" ", tag)
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}")
    except Exception as e:
        print(f"Error: {e}")
