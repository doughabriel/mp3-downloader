"""Final probes: find a route that actually returns a public playlist.

We distinguish 'route is dead/wrong' from 'playlist is private' by always
running a KNOWN-public control alongside the target.
"""
import urllib.request
import urllib.error
import json
import ssl
import secrets
import time

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")

# A guaranteed-public Spotify track (The Weeknd - Blinding Lights) for control.
CONTROL_TRACK = "0V3WPSxK6VfsMYSTl97D6d"
TARGET_PL = "36bzflyK94vil20dTCBc8Q"

BROWSER_HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "DNT": "1",
    "Origin": "https://open.spotify.com",
    "Referer": "https://open.spotify.com/",
    "sec-ch-ua": '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}

def raw(url, headers=None, method="GET", data=None, cookie=None):
    h = dict(headers or {})
    if cookie:
        h["Cookie"] = cookie
    req = urllib.request.Request(url, headers=h, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")
    except Exception as e:
        return -1, str(e)

print("### A. anonymous get_access_token (no cookie), 3 tries ###")
anon_token = None
for i in range(3):
    c, b = raw("https://open.spotify.com/get_access_token?reason=transport&productType=web_player", BROWSER_HEADERS)
    print(f"  try{i+1}: HTTP {c}  body={b[:120]!r}")
    if c == 200:
        anon_token = json.loads(b).get("accessToken")
        break
    time.sleep(1.5)

if anon_token:
    print(f"  ANON ACCESS TOKEN OK: {anon_token[:30]}...")
    ah = {"Authorization": f"Bearer {anon_token}", "User-Agent": UA, "Accept": "application/json"}
    for label, pid in [("TARGET", TARGET_PL), ("CONTROL-TRACK", CONTROL_TRACK)]:
        for host in ("https://open.spotify.com/v1", "https://api.spotify.com/v1"):
            kind = "playlists" if label == "TARGET" else "tracks"
            c, b = raw(f"{host}/{kind}/{pid}", ah)
            print(f"  [{c}] {host}/{kind}/{pid}  {b[:120]!r}")
else:
    print("  no anon access token (WAF-blocked)")

print("\n### B. client-token -> which host serves playlist metadata? ###")
c, b = raw("https://clienttoken.spotify.com/v1/clienttoken", BROWSER_HEADERS,
           method="POST", data=json.dumps({"client_data": {
               "client_version": "1.0.0", "client_id": "d8a5ed958d274c2e8ee717e6a4b0971d",
               "js_sdk_data": {"device_brand": "Windows", "device_model": "Windows", "os": "Windows",
                               "os_version": "Windows 10", "container_version": "",
                               "device_id": secrets.token_hex(16), "device_type": "computer",
                               "platform_identifier": ""}}}).encode())
token = json.loads(b).get("granted_token", {}).get("token") if c == 200 else None
print(f"  clienttoken: HTTP {c}, token={'OK' if token else 'NONE'}")
if token:
    ah = {"Authorization": f"Bearer {token}", "User-Agent": UA, "Accept": "application/json",
          "Referer": "https://open.spotify.com/", "Origin": "https://open.spotify.com"}
    # control track, many candidate hosts/paths
    for host in ("https://open.spotify.com/v1", "https://api.spotify.com/v1",
                 "https://api-partner.spotify.com/v1", "https://open.spotify.com/apex/v1"):
        for path in (f"tracks/{CONTROL_TRACK}", f"tracks/{CONTROL_TRACK}?fields=name,artists,duration_ms"):
            c2, b2 = raw(f"{host}/{path}", ah)
            ok = c2 == 200 and '"error"' not in b2[:30]
            print(f"  [{'OK' if ok else c2}] {host}/{path}  {b2[:100]!r}")
