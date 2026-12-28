import urllib.request
import urllib.error
import json
import ssl
import re
import gzip
import io

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"
playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# EXACT browser headers that Spotify accepts
headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Cache-Control': 'no-cache',
    'Pragma': 'no-cache',
    'Referer': 'https://open.spotify.com/',
    'Origin': 'https://open.spotify.com',
    'DNT': '1',
    'Upgrade-Insecure-Requests': '1',
    'Sec-Ch-Ua': '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    'Sec-Ch-Ua-Mobile': '?0',
    'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'Cookie': f'sp_dc={sp_dc}'
}

auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"
print(f"Testing Spotify auth with exact browser headers...")
print(f"URL: {auth_url}")

req = urllib.request.Request(auth_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        body = response.read()
        encoding = response.headers.get('Content-Encoding', '').lower()

        if 'gzip' in encoding:
            buf = io.BytesIO(body)
            with gzip.GzipFile(fileobj=buf) as f:
                body = f.read()
        elif 'deflate' in encoding:
            body = gzip.decompress(body)

        data = json.loads(body.decode())
        print(f"SUCCESS! Access token: {data.get('accessToken', 'NONE')[:50]}...")
        access_token = data.get('accessToken')

        if access_token:
            # Try to get playlist tracks
            tracks_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks?limit=100"
            track_headers = {
                'Authorization': f'Bearer {access_token}',
                'Accept': 'application/json',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
                'Referer': 'https://open.spotify.com/',
            }
            track_req = urllib.request.Request(tracks_url, headers=track_headers)
            try:
                with urllib.request.urlopen(track_req, timeout=15, context=ctx) as track_response:
                    tracks_body = track_response.read()
                    tracks_encoding = track_response.headers.get('Content-Encoding', '').lower()

                    if 'gzip' in tracks_encoding:
                        buf = io.BytesIO(tracks_body)
                        with gzip.GzipFile(fileobj=buf) as f:
                            tracks_body = f.read()
                    elif 'deflate' in tracks_encoding:
                        tracks_body = gzip.decompress(tracks_body)

                    tracks_data = json.loads(tracks_body.decode())
                    print(f"Tracks found: {len(tracks_data.get('items', []))}")
                    if tracks_data.get('items'):
                        for i, item in enumerate(tracks_data['items'][:5]):
                            track = item.get('track', {})
                            print(f"  {i+1}. {track.get('name')} by {', '.join(a.get('name') for a in track.get('artists', []))}")
                            print(f"     Duration: {track.get('duration_ms', 0)//1000}s")
            except urllib.error.HTTPError as e:
                print(f"Tracks HTTP Error: {e.code}")
                try:
                    body = e.read().decode('utf-8', errors='ignore')
                    print(f"Body: {body[:300]}")
                except:
                    pass
            except Exception as e:
                print(f"Tracks error: {e}")
except urllib.error.HTTPError as e:
    print(f"Auth HTTP Error: {e.code}")
    try:
        body = e.read().decode('utf-8', errors='ignore')
        print(f"Body: {body[:300]}")
    except:
        pass
except Exception as e:
    print(f"Auth Error: {e}")

# Also try the public page with React hydration data
print("\n" + "="*60)
print("Trying public page React hydration...")
public_url = f"https://open.spotify.com/playlist/{playlist_id}"
req = urllib.request.Request(public_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        body = response.read()
        encoding = response.headers.get('Content-Encoding', '').lower()

        if 'gzip' in encoding:
            buf = io.BytesIO(body)
            with gzip.GzipFile(fileobj=buf) as f:
                body = f.read()
        elif 'deflate' in encoding:
            body = gzip.decompress(body)

        html = body.decode('utf-8', errors='ignore')
        print(f"Status: {response.status}")
        print(f"Length: {len(html)}")

        # Look for React hydration data
        # Spotify often embeds JSON in script tags as __APOLLO_STATE__ or similar
        patterns = [
            r'window\.__APOLLO_STATE__\s*=\s*({.*?});',
            r'window\.__INITIAL_STATE__\s*=\s*({.*?});',
            r'window\.__PRELOADED_STATE__\s*=\s*({.*?});',
            r'"spotify:playlist:([^"]+)"',
            r'"entity":\s*({[^}]*"playlist"[^}]*})',
        ]

        for pattern in patterns:
            matches = re.findall(pattern, html, re.DOTALL)
            if matches:
                print(f"Found pattern: {pattern}")
                for match in matches[:3]:
                    try:
                        if match.startswith('{') or match.startswith('"spotify:'):
                            data = json.loads(match)
                            print(f"Parsed JSON: {json.dumps(data, indent=2)[:500]}")
                    except:
                        print(f"Raw match: {match[:200]}")

        # Look for specific track data
        if '"name"' in html and '"id"' in html and '"duration"' in html:
            print("HTML contains name/id/duration patterns")

        # Look for track cards
        if 'TrackCard' in html or 'track-row' in html:
            print("HTML contains track card references")

        # Look for any JSON in script tags
        scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
        for i, script in enumerate(scripts):
            if 'playlist' in script.lower() and ('track' in script.lower() or 'entity' in script.lower()):
                print(f"Script {i} contains playlist/track data")
                print(script[:500])

except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()