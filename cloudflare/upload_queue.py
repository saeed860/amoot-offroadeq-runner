#!/usr/bin/env python3
"""Upload a locally prepared private queue to the authenticated Amoot Cloudflare Worker."""
import argparse
import getpass
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URL = "https://amoot-offroadeq-runner.i-am-saeed4700.workers.dev"

def request_json(url, token, method="GET", payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                 "Content-Type": "application/json"}
    )
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            if exc.code == 429 or 500 <= exc.code < 600:
                last_error = RuntimeError(f"HTTP {exc.code}: {detail}")
                time.sleep(min(2 ** attempt, 12))
                continue
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            time.sleep(min(2 ** attempt, 12))
    raise RuntimeError(f"request failed after retries: {last_error}")

def main():
    p = argparse.ArgumentParser(description="Upload private batch files to Cloudflare KV.")
    p.add_argument("queue_dir", type=Path)
    p.add_argument("--job-id", required=True, help="Stable ID, letters/numbers/_/- only.")
    p.add_argument("--url", default=os.getenv("AMOOT_QUEUE_URL", DEFAULT_URL))
    args = p.parse_args()
    if not args.queue_dir.is_dir():
        p.error("queue directory does not exist")
    manifest_path = args.queue_dir / "manifest.json"
    if not manifest_path.is_file():
        p.error("manifest.json not found")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    batches = manifest.get("batches", [])
    if not batches or len(batches) != manifest.get("batch_count"):
        p.error("manifest batch list is missing or inconsistent")
    token = os.getenv("RUNNER_ADMIN_TOKEN") or getpass.getpass("Cloudflare RUNNER_ADMIN_TOKEN: ")
    if not token:
        p.error("admin token is required")
    base = args.url.rstrip("")
    base = args.url.rstrip("/")
    root = base + "/v1/jobs/" + args.job_id
    try:
        try:
            request_json(base + "/v1/jobs", token, "POST",
                         {"job_id": args.job_id, "expected_batches": len(batches)})
        except RuntimeError as exc:
            if "HTTP 409" not in str(exc):
                raise
            existing = request_json(root, token)
            if existing.get("expected_batches") != len(batches):
                raise RuntimeError("existing job has a different batch count; choose another job-id")
        for index, batch in enumerate(batches, 1):
            path = args.queue_dir / batch["file"]
            skus = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            result = request_json(
                root + "/batches/" + str(batch["batch"]), token, "PUT", {"skus": skus}
            )
            print(f"PASS batch {index}/{len(batches)}: {result.get('count', len(skus))} SKUs")
        status = request_json(root, token)
        print(f"COMPLETE: {status.get('stored_batches', 0)}/{status.get('expected_batches', 0)} batches stored.")
        print("Queue storage only. No OffroadEq requests were made.")
        return 0
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
