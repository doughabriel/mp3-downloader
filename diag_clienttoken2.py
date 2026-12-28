import urllib.request
import urllib.error
import json
import ssl

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

def post(url, payload, headers):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(), headers=headers, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
            return r.status, dict(r.headers), r.read().decode('utf-8', errors='ignore')
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode('utf-8', errors='ignore')

base_h = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Content-Type": "application/json",
}

# Try several payload shapes for clienttoken
variants = [
    ("empty {}", {}),
    ("client_data empty", {"client_data": {}}),
    ("web player client", {"client_data": {"client_id": "d8a5ed1b0ccf4d36ae38ef8708ee448c", "js_sdk_data": {"device_model": "unknown"}}}),
    ("device_class phone", {"client_data": {"client_id": "d8a5ed1b0ccf4d36ae38ef8708ee448c", "js_sdk_data": {"device_class": "phone", "device_model": "unknown"}}}),
    ("no client_data", {"client_data": {"js_sdk_data": {"device_model": "unknown"}}}),
]

for name, payload in variants:
    print(f"\n=== clienttoken [{name}] ===")
    code, hdrs, body = post("https://clienttoken.spotify.com/v1/clienttoken", payload, base_h)
    print(f"status={code}")
    print(f"body={body[:400]}")
    if code == 200:
        d = json.loads(body)
        tok = d.get("token")
        print(f"TOKEN: {tok[:40] if tok else None}... expirationTime={d.get('expirationTime')}")
        if tok:
            # Now use anon token on open.spotify.com/v1
            auth = dict(base_h)
            auth["Authorization"] = f"Bearer {tok}"
            pid = "36bzflyK94vil20dTCBc8Q"
            for ep in [f"https://open.spotify.com/v1/playlists/{pid}",
                       f"https://open.spotify.com/v1/playlists/{pid}/tracks?limit=3"]:
                c2, h2, b2 = post(ep, {}, auth) if "tracks" in ep else None, None, None
            # GET instead
            import urllib.request as u
            for ep in [f"https://open.spotify.com/v1/playlists/{pid}",
                      f"https://open.spotify.com/v1/playlists/{pid}/tracks?limit=3"]:
                g = u.Request(ep, headers=auth)
                try:
                    with u.urlopen(g, timeout=15, context=ctx) as r:
                        gd = json.loads(r.read().decode())
                        if "tracks" in ep:
                            print(f"\n{ep.split('/')[-1]}: status={r.status} total={gd.get('total')} items={len(gd.get('items',[]))}")
                            for it in gd.get("items", [])[:3]:
                                tr = it.get("track") or {}
                                arts = ", ".join(a.get("name","") for a in tr.get("artists",[]))
                                print(f"   - {tr.get('name')} — {arts}")
                        else:
                            print(f"\n{ep.split('/')[-1]}: status={r.status} name={gd.get('name')} total={gd.get('total')}")
                except urllib.error.HTTPError as e:
                    print(f"\n{ep} -> HTTP {e.code}: {e.read().decode()[:200]}")
        break
