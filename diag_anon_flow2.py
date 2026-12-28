"""Find the correct endpoint for the anonymous client token, and disambiguate
'playlist private' vs 'wrong endpoint' using a control public playlist."""
import urllib.request
import urllib.error
import json
import ssl
import secrets

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

def post(url, payload):
    h = {"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json",
         "Origin": "https://open.spotify.com", "Referer": "https://open.spotify.com/"}
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=h, method="POST")
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return r.status, r.read().decode("utf-8", errors="ignore")

def get(url, auth):
    h = {"User-Agent": UA, "Accept": "application/json"}
    h.update(auth)
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")

# 1. anon token (correct key: granted_token.token)
code, body = post("https://clienttoken.spotify.com/v1/clienttoken", {"client_data": {
    "client_version": "1.0.0",
    "client_id": "d8a5ed958d274c2e8ee717e6a4b0971d",
    "js_sdk_data": {"device_brand": "Windows", "device_model": "Windows", "os": "Windows",
                    "os_version": "Windows 10", "container_version": "",
                    "device_id": secrets.token_hex(16), "device_type": "computer",
                    "platform_identifier": ""}}})
d = json.loads(body)
token = d.get("granted_token", {}).get("token")
print(f"anon token: HTTP {code}, token={'OK' if token else 'NONE'}")
auth = {"Authorization": f"Bearer {token}"}

def probe(pid, label):
    print(f"\n########## {label}  (id={pid}) ##########")
    endpoints = [
        f"https://open.spotify.com/v1/playlists/{pid}",
        f"https://open.spotify.com/apex/v1/entity/playlist/{pid}",
        f"https://api.spotify.com/v1/playlists/{pid}",
    ]
    for ep in endpoints:
        c, b = get(ep, auth)
        snippet = b[:200].replace("\n", " ")
        print(f"  [{c}] {ep}")
        if c == 200 and "error" not in b[:20]:
            try:
                p = json.loads(b)
                print(f"       name={p.get('name')!r} total={p.get('total')}")
            except Exception:
                print(f"       {snippet}")

# control playlists that are definitely public + the target
probe("37i9dQZF1DXcX2Pv11Z9dDq", "spotify official (Top 50 Global)")
probe("36bzflyK94vil20dTCBc8Q", "TARGET")
