import urllib.request, urllib.error, json, ssl, urllib.parse, base64
ctx = ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
# Prove the Client Credentials OAuth endpoint is reachable (NOT edge-WAF-blocked).
# With a bogus secret it must return a clean JSON 4xx (invalid_client), not an Akamai 403 "URL Blocked".
enc = base64.b64encode(b"00000000000000000000000000000000:00000000000000000000000000000000").decode()
h = {"Authorization": f"Basic {enc}", "Content-Type":"application/x-www-form-urlencoded", "User-Agent": UA}
req = urllib.request.Request("https://accounts.spotify.com/api/token",
                             data=urllib.parse.urlencode({"grant_type":"client_credentials"}).encode(),
                             headers=h, method="POST")
try:
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        print("HTTP", r.status, r.read().decode()[:300])
except urllib.error.HTTPError as e:
    body = e.read().decode("utf-8","ignore")
    print("HTTP", e.code)
    print("WAF-blocked?" , ("URL Blocked" in body or "54113" in body))
    print("body:", body[:300])
