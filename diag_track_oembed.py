import urllib.request
import urllib.error
import json
import ssl

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"}

# 1. oEmbed for a KNOWN PUBLIC TRACK (Kendrick - DNA.)
tests = {
    "track_oembed": "https://open.spotify.com/oembed?url=https://open.spotify.com/track/4cIVOId5bQyIbZScZJgM4s",
    "track_page_og": "https://open.spotify.com/track/4cIVOId5bQyIbZScZJgM4s",
    "target_playlist_page_og": "https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q",
}

for name, url in tests.items():
    print(f"\n=== {name} ===")
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = resp.read().decode('utf-8', errors='ignore')
            print(f"Status: {resp.status}, len: {len(body)}")
            if "oembed" in name:
                try:
                    data = json.loads(body)
                    print(f"oEmbed JSON: {json.dumps(data, indent=2)[:600]}")
                except Exception:
                    print("Not JSON:", body[:300])
            else:
                import re
                for prop in ("og:title", "og:description", "og:image"):
                    m = re.search(rf'<meta property="{prop}" content="([^"]*)"', body)
                    if m:
                        print(f"{prop}: {m.group(1)[:150]}")
                t = re.search(r'<title>([^<]*)</title>', body)
                if t:
                    print(f"<title>: {t.group(1)}")
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}")
    except Exception as e:
        print(f"Error: {e}")
