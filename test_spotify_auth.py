import urllib.request
import urllib.error
import json
import ssl
import base64
import urllib.parse

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"
playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Try different approaches to get the access token

# 1. Current approach from the code
headers1 = {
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

# 2. Try with newer Chrome version
headers2 = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Cache-Control': 'no-cache',
    'Pragma': 'no-cache',
    'Referer': 'https://open.spotify.com/',
    'Origin': 'https://open.spotify.com',
    'DNT': '1',
    'Upgrade-Insecure-Requests': '1',
    'Sec-Ch-Ua': '"Chromium";v="126", "Google Chrome";v="126", "Not.A/Brand";v="24"',
    'Sec-Ch-Ua-Mobile': '?0',
    'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'Cookie': f'sp_dc={sp_dc}'
}

# 3. Try with Firefox
headers3 = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate, br',
    'Cache-Control': 'no-cache',
    'Pragma': 'no-cache',
    'Referer': 'https://open.spotify.com/',
    'Origin': 'https://open.spotify.com',
    'DNT': '1',
    'Upgrade-Insecure-Requests': '1',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'Cookie': f'sp_dc={sp_dc}'
}

auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"

print("Testing different User Agents for Spotify auth...")
for i, headers in enumerate([headers1, headers2, headers3], 1):
    print(f"\n--- Test {i} ---")
    print(f"User-Agent: {headers['User-Agent'][:50]}...")

    req = urllib.request.Request(auth_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            data = json.loads(response.read().decode())
            print(f"SUCCESS! Access token: {data.get('accessToken', 'NONE')[:50]}...")
            access_token = data.get('accessToken')
            if access_token:
                # Try to get playlist tracks
                tracks_url = f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks?limit=50"
                track_headers = {
                    'Authorization': f'Bearer {access_token}',
                    'Accept': 'application/json',
                    'User-Agent': headers['User-Agent'],
                    'Referer': 'https://open.spotify.com/',
                }
                track_req = urllib.request.Request(tracks_url, headers=track_headers)
                try:
                    with urllib.request.urlopen(track_req, timeout=15, context=ctx) as track_response:
                        tracks_data = json.loads(track_response.read().decode())
                        print(f"Tracks found: {len(tracks_data.get('items', []))}")
                        if tracks_data.get('items'):
                            for item in tracks_data['items'][:3]:
                                track = item.get('track', {})
                                print(f"  - {track.get('name')} by {', '.join(a.get('name') for a in track.get('artists', []))}")
                except Exception as e:
                    print(f"Tracks error: {e}")
            break
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code}")
        try:
            body = e.read().decode('utf-8', errors='ignore')
            print(f"Body: {body[:200]}")
        except:
            pass
    except Exception as e:
        print(f"Error: {e}")

# 4. Try Client Credentials if we had client_id/secret
print("\n=== Client Credentials (not configured) ===")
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
            print(f"Client Credentials token: {token_data.get('access_token', 'NONE')[:50]}...")
    except Exception as e:
        print(f"Client Credentials error: {e}")
else:
    print("Client Credentials not configured")