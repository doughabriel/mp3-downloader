import urllib.request
import urllib.error
import re
import ssl

playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Try to get the actual playlist title from the public page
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

try:
    req = urllib.request.Request(public_url, headers=headers)
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        html = response.read().decode('utf-8', errors='ignore')

    print(f"Status: {response.status}")
    print(f"Length: {len(html)}")

    # Look for og:title
    og_title = re.search(r'<meta property="og:title" content="([^"]+)"', html, re.IGNORECASE)
    if og_title:
        print(f"og:title: {og_title.group(1)}")

    # Look for <title>
    title_match = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
    if title_match:
        print(f"<title>: {title_match.group(1)}")

    # Look for any JSON data in the page
    json_patterns = [
        r'window\.__PRELOADED_STATE__\s*=\s*({.*?});',
        r'"playlist"\s*:\s*(\{.*?\})',
        r'"tracks"\s*:\s*(\{.*?\})',
        r'"entities"\s*:\s*(\{.*?\})',
        r'"data"\s*:\s*(\{.*?\})',
    ]

    for pattern in json_patterns:
        matches = re.findall(pattern, html, re.DOTALL)
        if matches:
            print(f"Found {pattern}: {matches[0][:200]}")

    # Look for track-related strings
    if '"name"' in html and '"id"' in html:
        print("Found name/id patterns")

    # Look for track list in script tags
    scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    for i, script in enumerate(scripts):
        if 'track' in script.lower() and 'playlist' in script.lower():
            print(f"Script {i} contains track/playlist data")
            print(script[:500])

except Exception as e:
    print(f"Error: {e}")
