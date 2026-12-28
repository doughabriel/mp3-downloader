import urllib.request
import urllib.error
import json
import ssl
import http.client

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json",
    "Origin": "https://open.spotify.com",
    "Referer": "https://open.spotify.com/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "cross-site",
}

# Test A: clienttoken with proper payload (what the web player sends)
payloads = [
    {"client_data": {}},
    {"client_data": {"client_id": "d8a5ed1b0ccf4d36ae38ef8708ee448c", "js_sdk_data": {"device_model": "unknown"}}},
]

for i, payload in enumerate(payloads, 1):
    print(f"\n=== Test {i}: clienttoken payload={json.dumps(payload)} ===")
    req = urllib.request.Request(
        "https://clienttoken.spotify.com/v1/clienttoken",
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as resp:
            body = resp.read().decode()
            print(f"Status: {resp.status}")
            print(f"Body: {body[:300]}")
            data = json.loads(body)
            token = data.get("token")
            if token:
                print(f"\nGOT ANON TOKEN: {token[:40]}...")
                # Test B: use it on the public playlist API endpoint
                api_headers = dict(headers)
                api_headers["Authorization"] = f"Bearer {token}"
                api_url = f"https://open.spotify.com/v1/playlists/36bzflyK94vil20dTCBc8Q"
                areq = urllib.request.Request(api_url, headers=api_headers)
                try:
                    with urllib.request.urlopen(areq, timeout=15, context=ctx) as ar:
                        abody = ar.read().decode()
                        print(f"\nPlaylist API: {ar.status}, len={len(abody)}")
                        p = json.loads(abody)
                        print(f"Title: {p.get('name')}")
                        print(f"Total: {p.get('total')}")
                        print(f"URI: {p.get('uri')}")
                except urllib.error.HTTPError as e:
                    print(f"Playlist API HTTP {e.code}: {e.read().decode()[:300]}")
                break
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code}: {e.read().decode()[:200]}")
    except Exception as e:
        print(f"Error: {e}")
