import urllib.request
import urllib.error
import json
import ssl
import base64

sp_dc = "AQA8bpdoxlwpcfWfL0o6g7upBtW4VW97tKk0KW5hX2hpIiM5QmXgXDMg34ThNofFfGtFkUjEoV2eY6oLVZWVsENLzv8sJXGfKdD5iK5"
playlist_id = "36bzflyK94vil20dTCBc8Q"

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

# Try different headers to bypass WAF
headers_list = [
    # 1. Current code headers
    {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://open.spotify.com/',
        'Origin': 'https://open.spotify.com',
        'DNT': '1',
        'Upgrade-Insecure-Requests': '1',
        'sec-ch-ua': '"Chromium";v="125", "Google Chrome";v="125", "Not.A/Brand";v="24"',
        'sec-ch-ua-mobile': '?0',
        'sec-ch-ua-platform': '"Windows"',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Cookie': f'sp_dc={sp_dc}'
    },
    # 2. Without sec-ch-ua
    {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://open.spotify.com/',
        'Origin': 'https://open.spotify.com',
        'DNT': '1',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Cookie': f'sp_dc={sp_dc}'
    },
    # 3. Mobile user agent
    {
        'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://open.spotify.com/',
        'Origin': 'https://open.spotify.com',
        'DNT': '1',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Cookie': f'sp_dc={sp_dc}'
    },
    # 4. Android user agent
    {
        'User-Agent': 'Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
        'Referer': 'https://open.spotify.com/',
        'Origin': 'https://open.spotify.com',
        'DNT': '1',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
        'Cookie': f'sp_dc={sp_dc}'
    }
]

auth_url = "https://open.spotify.com/get_access_token?reason=transport&productType=web_player"

for i, headers in enumerate(headers_list, 1):
    print(f"\n=== Test {i} ===")
    req = urllib.request.Request(auth_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as response:
            data = json.loads(response.read().decode())
            print(f"SUCCESS! Access token: {data.get('accessToken', 'NONE')[:50]}...")
            break
    except urllib.error.HTTPError as e:
        print(f"HTTP Error: {e.code}")
        try:
            body = e.read().decode('utf-8', errors='ignore')
            print(f"Body: {body[:200]}")
        except:
            pass
    except Exception as e:
        print(f"Error: {e}")