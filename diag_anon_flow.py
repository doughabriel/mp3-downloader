"""Validate the anonymous Spotify Web-Player flow end-to-end.

clienttoken.spotify.com/v1/clienttoken -> anonymous access token ->
open.spotify.com/v1/playlists/{id} (+ /tracks) with public data, no sp_dc.
"""
import urllib.request
import urllib.error
import json
import ssl
import secrets

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
PID = "36bzflyK94vil20dTCBc8Q"

def post(url, payload, extra_headers=None):
    h = {
        "User-Agent": UA,
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://open.spotify.com",
        "Referer": "https://open.spotify.com/",
    }
    if extra_headers:
        h.update(extra_headers)
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")

def get(url, extra_headers=None):
    h = {"User-Agent": UA, "Accept": "application/json"}
    if extra_headers:
        h.update(extra_headers)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")

# 1. anonymous client token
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
code, body = post("https://clienttoken.spotify.com/v1/clienttoken", payload)
print(f"1. clienttoken: HTTP {code}")
print(f"   body: {body[:400]}")
if code != 200:
    raise SystemExit("clienttoken failed")
token = json.loads(body).get("token")
print(f"   token: {str(token)[:30]}...")

auth = {"Authorization": f"Bearer {token}"}

# 2. playlist metadata
code, body = get(f"https://open.spotify.com/v1/playlists/{PID}", auth)
print(f"\n2. playlist metadata: HTTP {code}")
if code == 200:
    p = json.loads(body)
    print(f"   name={p.get('name')!r} total={p.get('total')} owner={(p.get('owner') or {}).get('display_name')}")
    print(f"   images={[i.get('url') for i in (p.get('images') or [])][:1]}")
else:
    print(f"   {body[:300]}")

# 3. playlist tracks (first page)
code, body = get(f"https://open.spotify.com/v1/playlists/{PID}/tracks?limit=50", auth)
print(f"\n3. playlist tracks: HTTP {code}")
if code == 200:
    t = json.loads(body)
    print(f"   total={t.get('total')} returned={len(t.get('items', []))}")
    for it in (t.get("items") or [])[:5]:
        tr = it.get("track") or {}
        arts = ", ".join(a.get("name", "") for a in tr.get("artists", []))
        print(f"   - {tr.get('name')!r} — {arts!r} ({(tr.get('duration_ms') or 0)//1000}s) id={tr.get('id')}")
else:
    print(f"   {body[:300]}")
