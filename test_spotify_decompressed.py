import urllib.request
import urllib.error
import json
import re
import ssl
import gzip
import io
import random

def get_random_user_agent():
    chrome_versions = ["120.0.0.0", "121.0.0.0", "122.0.0.0", "123.0.0.0", "124.0.0.0", "125.0.0.0"]
    firefox_versions = ["121.0", "122.0", "123.0", "124.0"]

    if random.choice([True, False]):
        return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{random.choice(chrome_versions)} Safari/537.36"
    else:
        return f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{random.choice(firefox_versions)}) Gecko/20100101 Firefox/{random.choice(firefox_versions)}"

playlist_id = "36bzflyK94vil20dTCBc8Q"
urls = [
    f"https://open.spotify.com/embed/playlist/{playlist_id}",
    f"https://open.spotify.com/playlist/{playlist_id}",
    f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}",
]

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
    """Handle gzip/deflate encoding"""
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

for url in urls:
    print(f"\n--- Testing: {url} ---")
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            html = decompress_response(response)
            print(f"Status: {response.status}")
            print(f"Length: {len(html)}")

            if "open.spotify.com/oembed" in url:
                try:
                    data = json.loads(html)
                    print(f"oEmbed data: {json.dumps(data, indent=2)}")
                except:
                    print(f"oEmbed text: {html[:200]}")
            else:
                # Check for NEXT_DATA
                next_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                if next_match:
                    print("Found __NEXT_DATA__")
                    try:
                        next_data = json.loads(next_match.group(1))
                        # Print structure
                        props = next_data.get('props', {})
                        page_props = props.get('pageProps', {})
                        state = page_props.get('state', {})
                        data = state.get('data', {})
                        entity = data.get('entity', {})
                        playlist = entity.get('playlist', {})
                        tracks = playlist.get('tracks', {})

                        print(f"Tracks keys: {list(tracks.keys())}")
                        items = tracks.get('items', [])
                        print(f"Tracks count: {len(items)}")
                        if items:
                            print(f"First item: {json.dumps(items[0], indent=2)[:500]}")
                    except Exception as e:
                        print(f"Error parsing NEXT_DATA: {e}")
                else:
                    print("No __NEXT_DATA__ found")
                    if 'playlist' in html.lower():
                        # Look for other patterns
                        if '"id"' in html and '"name"' in html:
                            print("Found potential track data in HTML")
                    else:
                        print("HTML snippet:", html[:500].replace('\n', ' '))

    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code}")
        try:
            body = decompress_response(e)
            print(f"Body: {body[:300]}")
        except:
            pass
    except Exception as e:
        print(f"Error: {e}")
