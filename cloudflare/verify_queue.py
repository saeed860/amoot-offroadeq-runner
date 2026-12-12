#!/usr/bin/env python3
"""Verify and export the private Amoot SKU queue from Cloudflare.

This utility only reads the Amoot queue Worker. It does not contact any supplier,
perform price lookups, or write to the Amoot product database.
"""
import argparse
import getpass
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_URL = "https://amoot-offroadeq-runner.i-am-saeed4700.workers.dev"
DEFAULT_PREFIX = "amoot-cat-20261212"
EXPECTED_SKUS = 10043
PACKAGE_COUNT = 11


def request_json(url, token):
    req = urllib.request.Request(
        url, method="GET",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (Linux; Android 16; A142) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
            "Accept-Language": "en-US,en;q=0.9",
            "Cache-Control": "no-cache",
        }
    )
    last_error = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=45) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:400]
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
    parser = argparse.ArgumentParser(description="Verify and export the private Cloudflare SKU queue.")
    parser.add_argument("--url", default=os.getenv("AMOOT_QUEUE_URL", DEFAULT_URL))
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--expected-skus", type=int, default=EXPECTED_SKUS)
    parser.add_argument("--packages", type=int, default=PACKAGE_COUNT)
    parser.add_argument("--out-dir", type=Path, default=Path("data/cloudflare-verified"))
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", args.prefix):
        parser.error("invalid job prefix")
    if args.expected_skus < 1 or not 1 <= args.packages <= 100:
        parser.error("invalid expected counts")

    token = os.getenv("RUNNER_ADMIN_TOKEN") or getpass.getpass("Cloudflare RUNNER_ADMIN_TOKEN: ")
    if not token:
        parser.error("admin token is required")

    base = args.url.rstrip("/")
    all_skus = []
    package_reports = []
    try:
        for package_no in range(1, args.packages + 1):
            job_id = f"{args.prefix}-{package_no:02d}"
            root = f"{base}/v1/jobs/{job_id}"
            meta = request_json(root, token)
            expected_batches = int(meta.get("expected_batches", -1))
            if expected_batches < 1:
                raise RuntimeError(f"{job_id}: invalid expected_batches")
            package_skus = []
            for batch_no in range(1, expected_batches + 1):
                batch = request_json(f"{root}/batches/{batch_no}", token)
                skus = batch.get("skus")
                if not isinstance(skus, list) or not 1 <= len(skus) <= 50:
                    raise RuntimeError(f"{job_id} batch {batch_no}: invalid SKU list")
                if int(batch.get("count", -1)) != len(skus):
                    raise RuntimeError(f"{job_id} batch {batch_no}: count mismatch")
                if len(set(skus)) != len(skus):
                    raise RuntimeError(f"{job_id} batch {batch_no}: duplicate SKU")
                package_skus.extend(skus)
            if int(meta.get("package_skus", -1)) != len(package_skus):
                raise RuntimeError(f"{job_id}: package SKU count mismatch")
            package_reports.append({
                "job_id": job_id,
                "expected_batches": expected_batches,
                "stored_batches": expected_batches,
                "sku_count": len(package_skus),
                "status": "verified"
            })
            all_skus.extend(package_skus)
            print(f"PASS package {package_no}/{args.packages}: {len(package_skus)} SKUs, {expected_batches} batches")

        if len(all_skus) != args.expected_skus:
            raise RuntimeError(f"total SKU mismatch: expected {args.expected_skus}, found {len(all_skus)}")
        if len(set(all_skus)) != len(all_skus):
            raise RuntimeError("duplicate SKUs found across packages")

        args.out_dir.mkdir(parents=True, exist_ok=True)
        for report in package_reports:
            job_id = report["job_id"]
            root = f"{base}/v1/jobs/{job_id}"
            skus = []
            for batch_no in range(1, report["expected_batches"] + 1):
                batch = request_json(f"{root}/batches/{batch_no}", token)
                skus.extend(batch["skus"])
            (args.out_dir / f"{job_id}.txt").write_text("\n".join(skus) + "\n", encoding="utf-8")

        manifest = {
            "source": "Cloudflare Amoot private queue",
            "expected_skus": args.expected_skus,
            "verified_skus": len(all_skus),
            "unique_skus": len(set(all_skus)),
            "package_count": len(package_reports),
            "status": "verified",
            "packages": package_reports
        }
        (args.out_dir / "verified-manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"PASS: {len(all_skus)}/{args.expected_skus} unique SKUs verified.")
        print(f"Private export saved to: {args.out_dir.resolve()}")
        print("Queue verification only; no supplier requests or Amoot database writes were made.")
        return 0
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
