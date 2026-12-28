import urllib.request, urllib.error, json, ssl, secrets

ctx = ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

def tok():
    payload={"client_data":{"client_version":"1.0.0","client_id":"d8a5ed958d274c2e8ee717e6a4b0971d",
        "js_sdk_data":{"device_brand":"Windows","device_model":"Windows","os":"Windows","os_version":"Windows 10",
        "container_version":"","device_id":secrets.token_hex(16),"device_type":"computer","platform_identifier":""}}}
    for _ in range(3):
        req=urllib.request.Request("https://clienttoken.spotify.com/v1/clienttoken",
            data=json.dumps(payload).encode(),
            headers={"User-Agent":UA,"Content-Type":"application/json","Accept":"application/json"},method="POST")
        try:
            with urllib.request.urlopen(req,timeout=20,context=ctx) as r:
                t=json.loads(r.read().decode()).get("granted_token",{}).get("token")
                if t: return t
        except urllib.error.HTTPError: pass
    return None

def get(url,t):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json","Authorization":f"Bearer {t}"})
    try:
        with urllib.request.urlopen(req,timeout=20,context=ctx) as r: return r.status,r.read().decode()
    except urllib.error.HTTPError as e: return e.code,e.read().decode()

t=tok(); print("anon token:", "OK" if t else "FAIL")
# 1. can anon read browse catalog?
for label,url in [
    ("browse/categories","https://open.spotify.com/v1/browse/categories?limit=3"),
    ("search playlist","https://open.spotify.com/v1/search?q=rapcaviar&type=playlist&limit=3"),
    ("me","https://open.spotify.com/v1/me"),
]:
    c,b=get(url,t)
    print(f"[{c}] {label}: {b[:180]!r}")

# 2. if search worked, grab a definitely-public playlist id and test /v1/playlists + /tracks
import re
c,b=get("https://open.spotify.com/v1/search?q=rapcaviar&type=playlist&limit=5",t)
if c==200:
    pls=json.loads(b).get("playlists",{}).get("items",[])
    for p in pls:
        pid=p["id"]; print(f"\npublic playlist from catalog: {p.get('name')!r} ({pid}) owner={(p.get('owner') or {}).get('display_name')}")
        c2,b2=get(f"https://open.spotify.com/v1/playlists/{pid}",t)
        print(f"  [{c2}] /v1/playlists/{pid}: {b2[:120]!r}")
        c3,b3=get(f"https://open.spotify.com/v1/playlists/{pid}/tracks?limit=3",t)
        print(f"  [{c3}] /v1/playlists/{pid}/tracks: {b3[:200]!r}")
        break
    # now the target playlist with the SAME token/host
    c4,b4=get("https://open.spotify.com/v1/playlists/36bzflyK94vil20dTCBc8Q",t)
    print(f"\n[{c4}] TARGET /v1/playlists/36bzflyK94vil20dTCBc8Q: {b4[:150]!r}")
