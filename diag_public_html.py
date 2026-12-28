import urllib.request
import urllib.error
import json
import re
import ssl
import gzip

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"}

# Inspect the public playlist page HTML for the user's playlist
url = "https://open.spotify.com/playlist/36bzflyK94vil20dTCBc8Q"
req = urllib.request.Request(url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
        body = resp.read()
        enc = resp.headers.get('Content-Encoding', '').lower()
        if 'gzip' in enc:
            body = gzip.decompress(body)
        body = body.decode('utf-8', errors='ignore')
    print(f"Status: {resp.status}, len: {len(body)}")

    # og tags
    for prop in ("og:title", "og:description", "og:image"):
        m = re.search(rf'<meta property="{prop}" content="([^"]*)"', body)
        if m:
            print(f"{prop}: {m.group(1)[:200]}")

    # Look for JSON blobs inside script tags / window assignments
    # Find script tags with inline JSON-like content
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', body, re.DOTALL)
    print(f"\n{len(scripts)} script tags")
    for i, s in enumerate(scripts):
        s_strip = s.strip()
        if len(s_strip) > 50:
            # detect which keys are present
            kws = [k for k in ("window.", "playlist", "track", "entity", "data", "state", "apex", "redux", "initial-state", "APOLLO", "SPOTIFY_STATE", "entities") if k in s_strip]
            print(f"  script[{i}] len={len(s_strip)} markers={kws[:6]}")
            if 'window.' in s_strip and ('SPOTIFY' in s_strip or 'state' in s_strip.lower() or 'entity' in s_strip.lower()):
                print("    head:", s_strip[:200].replace("\n"," "))

    # Look for initial-state or apex data
    for marker in ["initial-state", "APOLLO_STATE", "window.spotify", "SPOTIFY_STATE", "apexClient", "entity", "\"tracks\"", "playlistUri", "uri=spotify"]:
        if marker in body:
            idx = body.find(marker)
            print(f"\nmarker '{marker}' at {idx}:")
            print("  ", body[max(0,idx-40):idx+160].replace("\n"," "))
except urllib.error.HTTPError as e:
    print(f"HTTP {e.code}")
except Exception as e:
    print(f"Error: {e}")
