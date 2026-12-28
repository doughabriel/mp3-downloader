import urllib.request
import urllib.error
import re
import ssl
import random

def get_random_user_agent():
    chrome_versions = ["120.0.0.0", "121.0.0.0", "122.0.0.0", "123.0.0.0", "124.0.0.0", "125.0.0.0"]
    firefox_versions = ["121.0", "122.0", "123.0", "124.0"]

    if random.choice([True, False]):
        return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{random.choice(chrome_versions)} Safari/537.36"
    else:
        return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{random.choice(firefox_versions)}) Gecko/20100101 Firefox/{random.choice(firefox_versions)}"

playlist_id = "36bzflyK94vil20dTCBc8Q"
public_url = f"https://open.spotify.com/playlist/{playlist_id}"

headers = {
    "User-Agent": get_random_user_agent(),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "max-age=0",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Ch-Ua": '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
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
            import gzip
            import io
            buf = io.BytesIO(data)
            with gzip.GzipFile(fileobj=buf) as f:
                return f.read().decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    elif 'deflate' in content_encoding:
        try:
            import gzip
            return gzip.decompress(data).decode('utf-8', errors='ignore')
        except:
            return data.decode('utf-8', errors='ignore')
    else:
        return data.decode('utf-8', errors='ignore')

req = urllib.request.Request(public_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        html = decompress_response(response)
        print(f"Status: {response.status}")
        print(f"Length: {len(html)}")

        # Look for any JSON data in script tags
        script_matches = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
        print(f"Found {len(script_matches)} script tags")

        for i, script in enumerate(script_matches):
            if '__NEXT_DATA__' in script or 'window.__NEXT_DATA__' in script:
                print(f"Script {i} contains NEXT_DATA")
                print(script[:500])
                break
            if 'playlist' in script.lower() and ('track' in script.lower() or 'entity' in script.lower()):
                print(f"Script {i} contains playlist/track data")
                print(script[:500])
                break

        # Look for window.__PRELOADED_STATE__ or similar
        if 'window.__PRELOADED_STATE__' in html:
            print("Found PRELOADED_STATE")
            match = re.search(r'window\.__PRELOADED_STATE__\s*=\s*({.*?});', html, re.DOTALL)
            if match:
                print(match.group(1)[:500])

        # Look for initial-state
        if 'initial-state' in html:
            print("Found initial-state")

        # Check for tracks in the HTML
        if '"name"' in html and '"id"' in html:
            print("Found name/id patterns")

        # Look for specific Spotify data structures
        patterns = [
            r'"tracks"',
            r'"album"',
            r'"artist"',
            r'"duration"',
            r'"spotify_id"',
            r'"entities"',
            r'"playlist"'
        ]

        for p in patterns:
            if p in html:
                print(f"Found {p} in HTML")

        print(f"\nFirst 2000 chars of HTML:")
        print(html[:2000])

except Exception as e:
    print(f"Error: {e}")
