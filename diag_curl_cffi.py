"""Decisive test: get_access_token via curl_cffi Chrome impersonation.

If Spotify's WAF 403 is TLS-fingerprint based, a real Chrome JA3/JA4 profile
passes it. This tests both the sp_dc cookie route AND the anonymous route.
"""
from curl_cffi import requests
import json

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://open.spotify.com/",
    "Origin": "https://open.spotify.com",
}

# 1. sp_dc route (private playlists + user context)
print("### get_access_token with sp_dc (Chrome TLS) ###")
r = requests.post(
    "https://open.spotify.com/get_access_token?reason=transport&productType=web_player",
    headers={**HEADERS, "Cookie": f"sp_dc={sp_dc}"},
    impersonate="chrome",
    timeout=20,
)
print(f"  HTTP {r.status_code}  body={r.text[:200]!r}")

token = None
if r.status_code == 200:
    token = r.json().get("accessToken")
    print(f"  ACCESS TOKEN OK: {token[:40] if token else None}...")

    # 2. use it on the target playlist
    if token:
        print("\n### target playlist via Web API ###")
        ah = {"Authorization": f"Bearer {token}", **HEADERS}
        pid = "36bzflyK94vil20dTCBc8Q"
        for host in ("https://open.spotify.com/v1", "https://api.spotify.com/v1"):
            rr = requests.get(f"{host}/playlists/{pid}", headers=ah, impersonate="chrome", timeout=20)
            print(f"  [{rr.status_code}] {host}/playlists/{pid}")
            if rr.status_code == 200:
                p = rr.json()
                print(f"    name={p.get('name')!r} total={p.get('total')} owner={(p.get('owner') or {}).get('display_name')}")
            else:
                print(f"    {rr.text[:200]}")

        print("\n### control: RapCaviar ###")
        rr = requests.get(f"https://api.spotify.com/v1/playlists/37i9dQZF1DXc4wF8bHb8vz", headers=ah, impersonate="chrome", timeout=20)
        print(f"  [{rr.status_code}] RapCaviar -> {rr.text[:150]}")
        rr2 = requests.get(f"https://api.spotify.com/v1/playlists/37i9dQZF1DX4J7ZoYkV4I0", headers=ah, impersonate="chrome", timeout=20)
        print(f"  [{rr2.status_code}] Top-50-global -> {rr2.text[:150]}")

# 3. anonymous route (no cookie)
print("\n### anonymous get_access_token (Chrome TLS, no cookie) ###")
r2 = requests.post(
    "https://open.spotify.com/get_access_token?reason=transport&productType=web_player",
    headers=HEADERS, impersonate="chrome", timeout=20,
)
print(f"  HTTP {r2.status_code}  body={r2.text[:200]!r}")
