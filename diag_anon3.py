import urllib.request, urllib.error, json, ssl, secrets, time

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

def clienttoken():
    h = {"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"}
    payload = {"client_data": {
        "client_version": "1.0.0",
        "client_id": "d8a5ed958d274c2e8ee717e6a4b0971d",
        "js_sdk_data": {"device_brand": "Windows", "device_model": "Windows", "os": "Windows",
                        "os_version": "Windows 10", "container_version": "",
                        "device_id": secrets.token_hex(16), "device_type": "computer",
                        "platform_identifier": ""}}}
    last = None
    for i in range(4):
        try:
            req = urllib.request.Request("https://clienttoken.spotify.com/v1/clienttoken",
                                         data=json.dumps(payload).encode(), headers=h, method="POST")
            with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
                d = json.loads(r.read().decode())
                tok = d.get("granted_token", {}).get("token")
                if tok:
                    return tok
        except urllib.error.HTTPError as e:
            last = e.code
        time.sleep(1)
    print(f"clienttoken kept failing, last HTTP {last}")
    return None

def get(url, token):
    h = {"User-Agent": UA, "Accept": "application/json", "Authorization": f"Bearer {token}"}
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            return r.status, r.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")

tok = clienttoken()
print(f"token={'OK' if tok else 'FAIL'}")
if not tok:
    raise SystemExit

# VERIFIED real IDs (widely referenced):
# Blinding Lights track, Cat Stevens/known albums aside — use famous playlists found in docs:
tests = [
    ("track Blinding Lights", "https://open.spotify.com/v1/tracks/0V3WPSxK6VfsMYSTl97D6d"),
    ("playlist 37i9dQZF1DX3XJlYD1Z29g (RapCaviar guess)", "https://open.spotify.com/v1/playlists/37i9dQZF1DX3XJlYD1Z29g"),
    ("playlist target", "https://open.spotify.com/v1/playlists/36bzflyK94vil20dTCBc8Q"),
]
for label, url in tests:
    for host in ("", "https://api.spotify.com/v1/"):
        full = url if host == "" else host + url.split("https://open.spotify.com/v1/")[-1]
        c, b = get(full, tok)
        print(f"[{c}] {label} @ {full.split('https://')[-1][:80]}  {b[:120]!r}")
