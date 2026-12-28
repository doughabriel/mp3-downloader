import urllib.request
import urllib.error
import json
import re
import ssl

playlist_id = "36bzflyK94vil20dTCBc8Q"
public_url = f"https://open.spotify.com/playlist/{playlist_id}"

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "max-age=0",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Ch-Ua": '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0",
    "Sec-Ch-Ua-Platform": '"Windows"',
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
}

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

req = urllib.request.Request(public_url, headers=headers)
try:
    with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
        html = response.read().decode('utf-8', errors='ignore')

    print(f"Status: {response.status}")
    print(f"Content Length: {len(html)}")

    # Find __NEXT_DATA__
    next_data_match = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.DOTALL)
    if next_data_match:
        next_data = json.loads(next_data_match.group(1))
        print("Full Next Data Structure:")
        print(json.dumps(next_data, indent=2))

        # Navigate to potential track locations
        props = next_data.get('props', {})
        page_props = props.get('pageProps', {})
        state = page_props.get('state', {})
        data = state.get('data', {})
        entity = data.get('entity', {})
        playlist = entity.get('playlist', {})
        tracks = playlist.get('tracks', {})

        print("\nTracks structure:", tracks.keys())
        print("Tracks items:", tracks.get('items', 'NO ITEMS'))
        print("Tracks count:", tracks.get('count', 'NO COUNT'))

        # If items exist, inspect first few
        items = tracks.get('items', [])
        if items:
            print(f"\nFirst {min(3, len(items))} items:")
            for i, item in enumerate(items[:3]):
                print(f"  Item {i}: {json.dumps(item, indent=2)}")
        else:
            print("NO TRACK ITEMS FOUND")

        # Also check for other data structures
        print("\nOther keys in next_data:", next_data.keys())
        print("Props keys:", props.keys())
        print("PageProps keys:", page_props.keys())
        print("State keys:", state.keys())

    else:
        print("No __NEXT_DATA__ found")
        # Look for other clues
        if '"tracks"' in html:
            print("Found 'tracks' in HTML")
        if 'playlist' in html.lower():
            print("Found 'playlist' in HTML")

except Exception as e:
    print(f"Error: {e}")
