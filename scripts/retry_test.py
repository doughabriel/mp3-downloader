#!/usr/bin/env python3
"""Self-contained regression test for repeated "Retry failed" on playlists.

No external YouTube URL: the backend is driven in-process through the real ASGI
app (httpx ASGITransport) with `analyze` stubbed to a fake 3-track playlist and
`_convert_track` stubbed so that every track fails on attempts 1..4 and
succeeds on attempt 5. That forces FOUR consecutive real retries, each of which
must requeue the failed tracks and move the job error -> running -> done/error.

For each resubscription the test also reads the SSE stream back and verifies the
load-bearing invariant that fixes the "2nd+ retry closes the panel" bug: the
replay must start at the LAST `retry_start` marker, so no terminal event from an
*earlier* cycle is ever replayed to a resubscribing client.

Run:  python -I scripts/retry_test.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

# Isolate runtime dirs before the app module reads Settings() at import time.
_TMP = Path(tempfile.mkdtemp(prefix="mp3retry_"))
for var in ("TEMP_DIR", "LOG_DIR", "DOWNLOAD_DIR", "LOCAL_DOWNLOAD_DIR"):
    os.environ[var] = str(_TMP / var)
os.environ["YTDLP_AUTO_UPDATE"] = "false"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
from fastapi import FastAPI  # noqa: E402

import backend.app.main as main  # noqa: E402
from backend.app.media import MediaEngine, MediaError  # noqa: E402

app: FastAPI = main.app
engine = main.engine

# ---------------------------------------------------------------------------
# Stubs
# ---------------------------------------------------------------------------

_TRACKS = [
    {"index": 1, "video_id": "aaaa", "title": "Song One", "channel": "A",
     "duration_seconds": 10, "url": "https://youtu.be/aaaa"},
    {"index": 2, "video_id": "bbbb", "title": "Song Two", "channel": "B",
     "duration_seconds": 12, "url": "https://youtu.be/bbbb"},
    {"index": 3, "video_id": "cccc", "title": "Song Three", "channel": "C",
     "duration_seconds": 9, "url": "https://youtu.be/cccc"},
]

# Per-track attempt counter, shared across every run + retry.
_attempts: dict[str, int] = {}
SUCCEED_ON_ATTEMPT = 5  # fail 1..4, succeed on 5 -> exactly 4 retries needed


async def fake_analyze(url: str) -> dict:
    return {
        "kind": "playlist",
        "playlist_id": "FAKEPL",
        "playlist_title": "Fake Retry Playlist",
        "title": "Fake Retry Playlist",
        "playlist_count": len(_TRACKS),
        "playlist_items": _TRACKS,
        "thumbnail_url": None,
        "channel": None,
        "source_url": url,
    }


async def fake_convert_track(pjob, track, work_dir) -> None:
    _attempts[track.key] = _attempts.get(track.key, 0) + 1
    n = _attempts[track.key]
    track.state = "downloading"
    pjob.update_track(track)
    await asyncio.sleep(0.02)
    if n < SUCCEED_ON_ATTEMPT:
        track.state = "error"
        track.error_code = "download_failed"
        track.error_message = f"simulated failure (attempt {n})"
    else:
        track.state = "done"
        track.progress = 100
        track.filename = f"{track.title}.mp3"
        track.has_cover = True
    pjob.update_track(track)


engine.analyze = fake_analyze
engine._convert_track = fake_convert_track

LOG: list[str] = []


def log(msg: str) -> None:
    print(msg)
    LOG.append(msg)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def wait_terminal(client: httpx.AsyncClient, job_id: str, label: str) -> dict:
    for _ in range(200):
        r = await client.get(f"/api/jobs/{job_id}/status")
        s = r.json()
        if s["state"] in ("done", "error"):
            return s
        await asyncio.sleep(0.02)
    raise AssertionError(f"{label}: job {job_id} did not reach a terminal state")


def parse_sse(raw: str) -> list[tuple[str, dict]]:
    """Parse a raw SSE body into [(event_name, data_dict), ...]."""
    events: list[tuple[str, dict]] = []
    name = "message"
    data_lines: list[str] = []

    def flush() -> None:
        if data_lines:
            try:
                payload = json.loads("\n".join(data_lines))
            except json.JSONDecodeError:
                payload = {"raw": "\n".join(data_lines)}
            events.append((name, payload))
        data_lines.clear()

    for line in raw.splitlines():
        if line.startswith("event:"):
            name = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:"):].lstrip())
        elif line.strip() == "":
            flush()
            name = "message"
    flush()
    return events


def first_index_of(evts: list[tuple[str, dict]], etype: str) -> int:
    for i, (n, _) in enumerate(evts):
        if n == etype:
            return i
    return -1


async def main() -> int:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        log("=" * 68)
        log("INITIAL RUN")
        log("=" * 68)
        r = await client.post("/api/playlist/convert", json={
            "url": "https://www.youtube.com/playlist?list=FAKEPL",
            "bitrate_kbps": "128", "clean_title": True,
        })
        log(f"POST /api/playlist/convert -> {r.status_code} {r.text}")
        body = r.json()
        if not body.get("ok"):
            log(f"FATAL: convert rejected: {body}")
            return 1
        job_id = body["job_id"]
        log(f"job_id={job_id} tracks={body['tracks']}")

        s = await wait_terminal(client, job_id, "initial")
        log(f"initial terminal: state={s['state']} retry_count={s.get('retry_count')} "
            f"tracks={[(t['track_id'], t['state']) for t in s['tracks']]}")
        assert s["state"] == "error", "initial run should end in error (all tracks fail attempt 1)"

        for k in range(1, 5):
            log("-" * 68)
            log(f"RETRY {k}")
            log("-" * 68)
            rr = await client.post(f"/api/playlist/{job_id}/retry")
            log(f"POST /api/playlist/{job_id}/retry -> {rr.status_code} {rr.text}")
            rb = rr.json()
            assert rr.status_code == 200, f"retry {k} unexpected status {rr.status_code}"
            retried = rb.get("retried", 0)

            # Resubscribe to SSE: this is exactly what the frontend does after
            # a retry (EventSource with Last-Event-ID replay).
            ev = await client.get(f"/api/jobs/{job_id}/events")
            evts = parse_sse(ev.text)
            names = [n for n, _ in evts]
            log(f"SSE replay events: {names}")
            log(f"SSE replay: retry_start count={sum(1 for n,_ in evts if n=='retry_start')} "
                f"done count={sum(1 for n,_ in evts if n=='done')} "
                f"error count={sum(1 for n,_ in evts if n=='error')}")

            # The load-bearing invariant: the replay begins at the LAST retry
            # marker, so every terminal event in the replay belongs to the
            # CURRENT cycle, never to an earlier one. If a stale `done`/`error`
            # from a previous cycle appears, the frontend panel would finish
            # early mid-retry — that was the reported bug.
            first_marker = first_index_of(evts, "retry_start")
            stale_terminals = [
                i for i, (n, _) in enumerate(evts)
                if n in ("done", "error") and first_marker != -1 and i < first_marker
            ]
            log(f"SSE replay: first retry_start at idx={first_marker}; "
                f"stale terminals before it: {stale_terminals}")
            assert not stale_terminals, (
                f"retry {k}: SSE replay still contains a stale terminal event "
                f"from an earlier cycle -> panel would close early"
            )

            s = await wait_terminal(client, job_id, f"retry {k}")
            rc = s.get("retry_count")
            log(f"after retry {k}: state={s['state']} retry_count={rc} "
                f"retried={retried} tracks={[(t['track_id'], t['state']) for t in s['tracks']]}")

            if k < 4:
                # attempts 1..4 all fail, so every one of retries 1..3 must have
                # requeued all 3 tracks and left the job in 'error' again.
                assert retried == 3, f"retry {k} expected to requeue 3 tracks, got {retried}"
                assert s["state"] == "error", f"retry {k} expected job 'error', got {s['state']}"
                assert rc == k, f"retry {k} expected retry_count {k}, got {rc}"
            else:
                # attempt 5 succeeds -> retry 4 requeues 3, they finish 'done',
                # and the job converges to 'done'.
                assert retried == 3, f"retry 4 expected to requeue 3, got {retried}"
                assert s["state"] == "done", f"retry 4 expected job 'done', got {s['state']}"
                assert rc == 4, f"retry 4 expected retry_count 4, got {rc}"
                for t in s["tracks"]:
                    assert t["state"] == "done", f"track {t['track_id']} not done: {t['state']}"

    log("=" * 68)
    log("ALL 4 RETRY ROUNDS PASSED")
    log("=" * 68)
    log(f"attempts per track: {_attempts}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except AssertionError as e:
        log(f"FAILED: {e}")
        sys.exit(1)
