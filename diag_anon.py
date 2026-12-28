import urllib.request
import urllib.error
import json
import ssl

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Test the ANONIMOUS web-player flow (no sp_dc cookie needed)
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
}

def get(url, h):
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
            return r.status, r.read().decode('utf-8', errors='ignore')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', errors='ignore')

# 1. Anonymous access token (no cookies)
print("=== 1. anonymous get_access_token ===")
code, body = get("https://open.spotify.com/get_access_token?reason=transport&productType=web_player", headers)
print(f"status={code}")
if code == 200:
    data = json.loads(body)
    aPT = data.get("accessToken")
    print(f"aPT = {aPT[:30]}... (expires {data.get('expiresIn')}s)")
else:
    print(body[:300])
    aPT = None

if aPT:
    auth = dict(headers); auth["Authorization"] = f"Bearer {aPT}"
    pid = "36bzflyK94vil20dTCBc8Q"
    # 2. fetch the playlist entity via open.spotify.com/v1 (anonymous aPT works for public data)
    print("\n=== 2. open.spotify.com/v1/playlist (anon) ===")
    code, body = get(f"https://open.spotify.com/v1/playlists/{pid}", auth)
    print(f"status={code}")
    if code == 200:
        p = json.loads(body)
        print(f"name={p.get('name')} total={p.get('total')} owner={p.get('owner',{}).get('display_name')}")
    else:
        print(body[:300])

    # 3. fetch tracks
    print("\n=== 3. open.spotify.com/v1/playlist tracks (anon) ===")
    code, body = get(f"https://open.spotify.com/v1/playlists/{pid}/tracks?limit=5", auth)
    print(f"status={code}")
    if code == 200:
        t = json.loads(body)
        print(f"total={t.get('total')} items={len(t.get('items',[]))}")
        for it in t.get("items", [])[:3]:
            tr = it.get("track") or {}
            arts = ", ".join(a.get("name","") for a in tr.get("artists",[]))
            print(f"  - {tr.get('name')} — {arts} ({tr.get('duration_ms')}ms)")
    else:
        print(body[:300])
