import urllib.request, urllib.error, json, ssl, secrets, time

ctx = ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

def get_token():
    h={"User-Agent":UA,"Content-Type":"application/json","Accept":"application/json"}
    payload={"client_data":{"client_version":"1.0.0","client_id":"d8a5ed958d274c2e8ee717e6a4b0971d",
        "js_sdk_data":{"device_brand":"Windows","device_model":"Windows","os":"Windows","os_version":"Windows 10",
        "container_version":"","device_id":secrets.token_hex(16),"device_type":"computer","platform_identifier":""}}}
    for _ in range(3):
        try:
            req=urllib.request.Request("https://clienttoken.spotify.com/v1/clienttoken",data=json.dumps(payload).encode(),headers=h,method="POST")
            with urllib.request.urlopen(req,timeout=20,context=ctx) as r:
                d=json.loads(r.read().decode())
                t=d.get("granted_token",{}).get("token")
                if t: return t
        except urllib.error.HTTPError: time.sleep(1)
    return None

def get(url,tok):
    h={"User-Agent":UA,"Accept":"application/json","Authorization":f"Bearer {tok}"}
    req=urllib.request.Request(url,headers=h)
    try:
        with urllib.request.urlopen(req,timeout=20,context=ctx) as r: return r.status,r.read().decode()[:160]
    except urllib.error.HTTPError as e: return e.code,e.read().decode()[:160]

tok=get_token(); print(f"token={'OK' if tok else 'FAIL'}")
if tok:
    print("--- what can this anon token read? ---")
    for label,url in [
        ("me (user ctx)","https://api.spotify.com/v1/me"),
        ("catalog search (public)","https://api.spotify.com/v1/search?q=blinding+lights&type=track&limit=1"),
        ("known public track","https://api.spotify.com/v1/tracks/0V3WPSxK6VfsMYSTl97D6d"),
        ("target playlist","https://api.spotify.com/v1/playlists/36bzflyK94vil20dTCBc8Q"),
        ("open.spotify apex entity","https://open.spotify.com/apex/v1/entity/playlist/36bzflyK94vil20dTCBc8Q"),
    ]:
        c,b=get(url,tok)
        print(f"[{c}] {label}: {b!r}")
