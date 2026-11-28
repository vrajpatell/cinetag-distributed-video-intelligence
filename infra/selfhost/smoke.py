"""Exercise the disposable Compose stack with a real media file and signed HTTP requests."""

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

API = "http://127.0.0.1:18421"
MEDIA = "http://127.0.0.1:18422"


def request(url, *, data=None, headers=None, method="GET"):
    req = Request(url, method=method, headers=headers or {}, data=data)
    try:
        with urlopen(req, timeout=60) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def api(path, payload=None):
    headers = {"X-API-Key": os.environ["ADMIN_API_KEY"], "Content-Type": "application/json"}
    method = "POST" if payload is not None else "GET"
    body = json.dumps(payload).encode() if payload is not None else None
    status, result = request(API + path, headers=headers, method=method, data=body)
    assert status == 200, (method, path, status)
    return json.loads(result)


def main():
    assert request(API + "/ready")[0] == 200
    assert request(API + "/api/videos")[0] == 401
    scrape = {"X-API-Key": os.environ["METRICS_API_KEY"]}
    assert request(API + "/metrics", headers=scrape)[0] == 200
    assert request(API + "/api/videos", headers=scrape)[0] == 401
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "clip.mp4"
        subprocess.run([
            "ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:duration=2",
            "-f", "lavfi", "-i", "sine=duration=2", "-c:v", "libx264", "-c:a", "aac", str(path),
        ], check=True)
        content = path.read_bytes()
    descriptor = api("/api/uploads/init", {
        "filename": "clip.mp4", "content_type": "video/mp4", "size_bytes": len(content),
    })
    upload = descriptor["upload_url"]
    assert upload.startswith(MEDIA + "/cinetag-media/")
    assert request(upload, method="PUT", data=content[:16], headers=descriptor["required_headers"])[0] == 403
    status, _ = request(upload, method="PUT", data=content, headers=descriptor["required_headers"])
    assert status == 200, ("signed PUT", status)
    video = descriptor["video_id"]
    job = api("/api/uploads/complete", {"video_id": video, "storage_key": descriptor["storage_key"]})
    for _ in range(120):
        state = api(f"/api/jobs/{job['job_id']}")["status"]
        if state not in {"queued", "running"}:
            break
        time.sleep(1)
    assert state == "completed", state
    playback = api(f"/api/videos/{video}/playback")["url"]
    assert request(playback.partition("?")[0])[0] == 403
    status, sample = request(playback, headers={"Range": "bytes=0-15"})
    assert status == 206 and sample == content[:16], ("range playback", status)
    print("Private access, signed upload, worker processing and range playback passed.")


if __name__ == "__main__":
    main()
