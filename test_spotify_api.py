import urllib.request
import urllib.error
import urllib.parse
import json
import ssl
import base64

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"
playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Try Spotify Web API with sp_dc cookie
print("=== Testing Spotify Web API with sp_dc ===")
auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Referer': 'https://open.spotify.com/',
    'Origin': 'https://open.spotify.com',
    'DNT': '1',
    'Upgrade-Insecure-Requests': '1',
    'sec-ch-ua': '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"Windows"',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'Cookie': f'sp_dc={sp_dc}'
}

req = urllib.request.Request(auth_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        data = json.loads(response.read().decode())
        print(f"Access token: {data.get('accessToken', 'NONE')[:50]}...")
        access_token = data.get('accessToken')
        if access_token:
            # Try to get playlist tracks
            tracks_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks"
            track_headers = {
                'Authorization': f'Bearer {access_token}',
                'Accept': 'application/json',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36',
            }
            track_req = urllib.request.Request(tracks_url, headers=track_headers)
            try:
                with urllib.request.urlopen(track_req, timeout=15, context=ctx) as track_response:
                    tracks_data = json.loads(track_response.read().decode())
                    print(f"Tracks found: {len(tracks_data.get('items', []))}")
                    if tracks_data.get('items'):
                        first = tracks_data['items'][0].get('track', {})
                        print(f"First track: {first.get('name')} by {', '.join(a.get('name') for a in first.get('artists', []))}")
            except Exception as e:
                print(f"Tracks error: {e}")
except urllib.error.HTTPError as e:
    print(f"Auth HTTP Error: {e.code}")
    try:
        body = e.read().decode('utf-8', errors='ignore')
        print(f"Body: {body[:200]}")
    except:
        pass
except Exception as e:
    print(f"Auth Error: {e}")

# Try Client Credentials
print("\n=== Testing Client Credentials ===")
client_id = ""
client_secret = ""
if client_id and client_secret:
    token_url = "https://accounts.spotify.com/api/token"
    credentials = f"{client_id}:{client_secret}"
    encoded = base64.b64encode(credentials.encode()).decode()
    headers = {
        'Authorization': f'Basic {encoded}',
        'Content-Type': 'application/x-www-form-urlencoded',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36',
    }
    data = urllib.parse.urlencode({'grant_type': 'client_credentials'}).encode()
    req = urllib.request.Request(token_url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            token_data = json.loads(response.read().decode())
            print(f"Client Credentials token: {token_data.get('accessToken', 'NONE')[:50]}...")
    except Exception as e:
        print(f"Client Credentials error: {e}")
else:
    print("Client Credentials not configured")
