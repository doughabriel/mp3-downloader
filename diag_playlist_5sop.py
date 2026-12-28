import urllib.request
import urllib.error
import json
import re
import ssl
import gzip
import io
import secrets

playlist_id = "5sopFyNQaJYfJHMYmE1GJK"
PLAYLIST_URL = f"https://open.spotify.com/playlist/{playlist_id}"
EMBED_URL = f"https://open.spotify.com/embed/playlist/{playlist_id}"
OAUTH_URL = f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}"

# Headers like a real browser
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

def test_url(url, name):
    print(f"\n=== {name}: {url} ===")
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            html = decompress(resp)
            print(f"Status: {resp.status}, Length: {len(html)}")

            if "oembed" in url:
                try:
                    data = json.loads(html)
                    print(f"oEmbed data: {json.dumps(data, indent=2)[:500]}")
                except:
                    print(f"oEmbed text: {html[:500]}")
            else:
                # Check for NEXT_DATA
                next_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
                if next_match:
                    print("Found __NEXT_DATA__")
                    try:
                        next_data = json.loads(next_match.group(1))
                        # Navigate to tracks in the Redux state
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
                        else:
                            print("NO TRACK ITEMS FOUND")

                        # Also check for other track data structures
                        print(f"PageProps keys: {list(page_props.keys())}")
                        print(f"State keys: {list(state.keys())}")

                    except Exception as e:
                        print(f"Error parsing NEXT_DATA: {e}")
                else:
                    print("No __NEXT_DATA__ found")
                    # Look for other JSON structures
                    if '"name"' in html and '"id"' in html:
                        print("Found name/id patterns in HTML")
                    if 'playlist' in html.lower():
                        print("Found 'playlist' in HTML")
                    if 'track' in html.lower():
                        print("Found 'track' in HTML")

                    # Look for og:title
                    og_title = re.search(r'<meta property="og:title" content="([^"]+)"', html, re.IGNORECASE)
                    if og_title:
                        print(f"og:title: {og_title.group(1)}")

                    # Look for <title>
                    title_match = re.search(r'<title>([^<]+)</title>', html, re.IGNORECASE)
                    if title_match:
                        print(f"<title>: {title_match.group(1)}")

    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code}")
        try:
            body = decompress(e)
            print(f"Body: {body[:300]}")
        except:
            pass
    except Exception as e:
        print(f"Error: {e}")

# Test all URLs
test_url(EMBED_URL, "Embed")
test_url(PLAYLIST_URL, "Public Page")
test_url(OAUTH_URL, "oEmbed")

# Test anonymous client token flow
print("\n=== ANONYMOUS CLIENT TOKEN FLOW ===")
def get_client_token():
    payload = {"client_data": {
        "client_version": "1.0.0",
        "client_id": "d8a5ed958d274c2e8ee717e6a4b0971d",
        "js_sdk_data": {
            "device_brand": "Windows",
            "device_model": "Windows",
            "os": "Windows",
            "os_version": "Windows 10",
            "container_version": "",
            "device_id": secrets.token_hex(16),
            "device_type": "computer",
            "platform_identifier": "",
        },
    }}
    req = urllib.request.Request(
        "https://clienttoken.spotify.com/v1/clienttoken",
        data=json.dumps(payload).encode(),
        headers={**HEADERS, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = decompress(resp)
            data = json.loads(body)
            return data.get("granted_token", {}).get("token")
    except Exception as e:
        print(f"Client token error: {e}")
        return None

token = get_client_token()
if token:
    print(f"Token: {token[:30]}...")

    # Test playlist API with token
    api_headers = {
        **HEADERS,
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    # Test tracks endpoint
    tracks_url = f"https://open.spotify.com/v1/playlists/{playlist_id}/tracks?limit=50"
    req = urllib.request.Request(tracks_url, headers=api_headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = decompress(resp)
            data = json.loads(body)
            print(f"Playlist API tracks: {len(data.get('items', []))} items")
            if data.get('items'):
                for item in data['items'][:3]:
                    track = item.get('track', {})
                    print(f"  - {track.get('name')} by {', '.join(a.get('name') for a in track.get('artists', []))}")
            else:
                print("  No tracks found in API response")
    except urllib.error.HTTPError as e:
        print(f"Playlist API HTTP Error: {e.code}")
        try:
            body = decompress(e)
            print(f"Body: {body[:300]}")
        except:
            pass
    except Exception as e:
        print(f"Playlist API Error: {e}")
else:
    print("Failed to get client token")
