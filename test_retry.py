import requests
import time
import json

BASE_URL = "http://127.0.0.1:8000"

def test_playlist_retry_flow():
    # 1. Analyze a small playlist (using a real but short one if possible, or just a known one)
    # Using a known playlist URL from previous logs if possible, or a sample one.
    playlist_url = "https://www.youtube.com/playlist?list=PL3vFh6L2LzW_iVp0D2Xh3R_2_S-_qGq_S" # Sample small playlist
    print(f"\n[1] Analyzing playlist: {playlist_url}")
    res = requests.post(f"{BASE_URL}/api/analyze", json={"url": playlist_url})
    preview = res.json()
    if not preview.get("ok"):
        print("Analyze failed:", preview)
        return

    # 2. Convert playlist
    print("[2] Starting conversion")
    res = requests.post(f"{BASE_URL}/api/playlist/convert", json={
        "url": playlist_url,
        "bitrate_kbps": "128",
        "clean_title": True
    })
    job_data = res.json()
    job_id = job_data["job_id"]
    print(f"Job created: {job_id}")

    # 3. Simulate failure by blocking network or using a malformed URL if we could, 
    # but here we just wait for it to finish/fail naturally.
    # To truly test "retry", we need some tracks to fail.
    # Since I can't easily force a fail in a real network, I'll check the current status.
    
    def wait_for_terminal(jid):
        print(f"Waiting for job {jid} to reach terminal state...")
        while True:
            r = requests.get(f"{BASE_URL}/api/jobs/{jid}/status")
            status_data = r.json()
            state = status_data.get("state")
            print(f"  State: {state} | Progress: {status_data.get('percent')}%")
            if state in ["done", "error"]:
                return status_data
            time.sleep(2)

    status = wait_for_terminal(job_id)
    
    # 4. First Retry
    print("\n[4] Triggering FIRST Retry")
    res = requests.post(f"{BASE_URL}/api/playlist/{job_id}/retry")
    retry_data = res.json()
    print(f"Retry response: {retry_data}")
    
    status = wait_for_terminal(job_id)

    # 5. Second Retry
    print("\n[5] Triggering SECOND Retry")
    res = requests.post(f"{BASE_URL}/api/playlist/{job_id}/retry")
    retry_data = res.json()
    print(f"Retry response: {retry_data}")
    
    status = wait_for_terminal(job_id)

if __name__ == "__main__":
    test_playlist_retry_flow()
