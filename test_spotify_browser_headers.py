import urllib.request
import urllib.error
import json
import ssl

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"
playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Try with EXACT browser headers
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "Referer": "https://open.spotify.com/",
    "Origin": "https://open.spotify.com",
    "DNT": "1",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Ch-Ua": '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "Cookie": f"sp_dc={sp_dc}"
}

# Try the get_access_token endpoint
auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"
print(f"Testing: {auth_url}")
req = urllib.request.Request(auth_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        data = json.loads(response.read().decode())
        print(f"Access token: {data.get('accessToken', 'NONE')[:50]}...")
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
                    tracks_data = json.loads(track_response.read().decode())
                    print(f"Tracks found: {len(tracks_data.get('items', []))}")
                    if tracks_data.get('items'):
                        for i, item in enumerate(tracks_data['items'][:3]):
                            track = item.get('track', {})
                            print(f"  {i+1}. {track.get('name')} by {', '.join(a.get('name') for a in track.get('artists', []))}")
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