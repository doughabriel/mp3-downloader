import urllib.request, urllib.error, json, re, ssl, gzip, io

ctx = ssl.create_default_context(); ctx.check_hostname=False; ctx.verify_mode=ssl.CERT_NONE
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
            body = r.read()
            if r.headers.get("Content-Encoding","").lower() == "gzip":
                body = gzip.GzipFile(fileobj=io.BytesIO(body)).read()
            return r.status, body.decode("utf-8","ignore")
    except urllib.error.HTTPError as e:
        return e.code, ""

def check_embed(pid, label):
    c, html = fetch(f"https://open.spotify.com/embed/playlist/{pid}")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if not m:
        print(f"[{c}] {label} {pid}: no NEXT_DATA")
        return
    d = json.loads(m.group(1))
    pp = d.get("props",{}).get("pageProps",{})
    status = pp.get("status")
    tracks = d.get("props",{}).get("pageProps",{}).get("state",{})
    print(f"[{c}] {label} {pid}: pageProps.status={status} title={pp.get('title')!r} has_state={'state' in pp}")

# Control: definitely-public Spotify-curated playlists (well-known IDs)
check_embed("37i9dQZF1DX3XJlYD1Z29g", "RapCaviar")
check_embed("37i9dQZF1DX4Ujvu4ntZf4", "All Out 2014 (guess)")
# Target
check_embed("36bzflyK94vil20dTCBc8Q", "TARGET")
