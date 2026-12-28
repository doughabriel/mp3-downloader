import urllib.request
import urllib.error
import json
import ssl

playlist_id = "36bzflyK94vil20dTCBc8Q"
urls = {
    "embed": f"https://open.spotify.com/embed/playlist/{playlist_id}",
    "playlist": f"https://open.spotify.com/playlist/{playlist_id}",
    "oembed": f"https://open.spotify.com/oembed?url=https://open.spotify.com/playlist/{playlist_id}",
    "anon_token": "https://clienttoken.spotify.com/v1/clienttoken"
}

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

def diag():
    # Bypass SSL verification for testing if needed
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    for name, url in urls.items():
        print(f"\n--- Testing {name}: {url} ---")
        try:
            req = urllib.request.Request(url, headers=headers)
            if name == "anon_token":
                data = {
                    "client_data": {
                        "client_id": "d8a5ed1b0ccf4d36ae38ef8708ee448c",
                        "js_sdk_data": {"device_model": "unknown"}
                    }
                }
                req.data = json.dumps(data).encode('utf-8')
                req.add_header('Content-Type', 'application/json')

            with urllib.request.urlopen(req, timeout=10, context=ctx) as r:
                body = r.read().decode('utf-8', errors='ignore')
                print(f"Status: {r.status}")
                print(f"Final URL: {r.url}")
                print(f"Content Length: {len(body)}")

                if name == "oembed" or name == "anon_token":
                    try:
                        print("Snippet (JSON):", json.dumps(json.loads(body), indent=2)[:500])
                    except:
                        print("Snippet (Text):", body[:500])
                else:
                    if "__NEXT_DATA__" in body:
                        print("Found __NEXT_DATA__")
                        try:
                            start = body.find('<script id="__NEXT_DATA__" type="application/json">') + len('<script id="__NEXT_DATA__" type="application/json">')
                            end = body.find('</script>', start)
                            next_data = json.loads(body[start:end])
                            print("Next Data Keys:", next_data.keys())
                            if "props" in next_data:
                                print("Props Keys:", next_data["props"].keys())
                                if "pageProps" in next_data["props"]:
                                    print("PageProps Keys:", next_data["props"]["pageProps"].keys())
                                    if "state" in next_data["props"]["pageProps"]:
                                        state = next_data["props"]["pageProps"]["state"]
                                        print("State Keys:", state.keys())
                        except Exception as e:
                            print(f"Error parsing NEXT_DATA: {e}")

                    if "initial-state" in body:
                        print("Found initial-state")
                    if "application/ld+json" in body:
                        print("Found application/ld+json")
                    print("Snippet:", body[:500].replace('\n', ' '))

        except urllib.error.HTTPError as e:
            print(f"HTTP Error: {e.code}")
            try:
                print("Error Body Snippet:", e.read().decode('utf-8', errors='ignore')[:200])
            except:
                pass
        except Exception as e:
            print(f"Failed: {e}")

if __name__ == "__main__":
    diag()
