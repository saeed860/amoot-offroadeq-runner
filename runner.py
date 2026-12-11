#!/usr/bin/env python3
"""Private-data-safe Amoot queue preparation. No network requests are made."""
import argparse, csv, json, re, sys
from datetime import datetime, timezone
from pathlib import Path

def normalize_sku(value):
    return re.sub(r"\\s+", "", (value or "").strip()).upper()

def read_skus(csv_path, column):
    total = invalid = duplicates = 0
    seen, skus = set(), []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or column not in reader.fieldnames:
            raise ValueError(f"required column '{column}' missing; found: {reader.fieldnames}")
        for row in reader:
            total += 1
            sku = normalize_sku(row.get(column, ""))
            if not sku:
                invalid += 1
            elif sku in seen:
                duplicates += 1
            else:
                seen.add(sku)
                skus.append(sku)
    return total, invalid, duplicates, skus

def prepare(args):
    if not args.csv_file.is_file():
        print(f"FAIL: input file not found: {args.csv_file}", file=sys.stderr); return 2
    if not 1 <= args.batch_size <= 500:
        print("FAIL: batch size must be between 1 and 500", file=sys.stderr); return 2
    try:
        total, invalid, duplicates, skus = read_skus(args.csv_file, args.sku_column)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr); return 2
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("batch-*.txt"): old.unlink()
    batches = []
    for offset in range(0, len(skus), args.batch_size):
        number = len(batches) + 1
        chunk = skus[offset:offset + args.batch_size]
        filename = f"batch-{number:05d}.txt"
        (out / filename).write_text("\n".join(chunk) + "\n", encoding="utf-8")
        batches.append({"batch": number, "file": filename, "count": len(chunk), "status": "queued"})
    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_file_name": args.csv_file.name, "sku_column": args.sku_column,
        "batch_size": args.batch_size, "source_rows": total, "unique_skus": len(skus),
        "duplicate_rows": duplicates, "empty_sku_rows": invalid,
        "batch_count": len(batches), "processed": 0, "failed": 0,
        "status": "prepared", "batches": batches
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: rows={total}, unique_skus={len(skus)}, duplicates={duplicates}, empty={invalid}, batches={len(batches)}, batch_size={args.batch_size}")
    print(f"Private queue prepared at: {out.resolve()}")
    print("NOTE: queue preparation only; no OffroadEq requests were sent.")
    return 0 if skus else 1

def main():
    parser = argparse.ArgumentParser(description="Prepare a private Amoot SKU queue.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare", help="Validate, deduplicate and split a private CSV.")
    p.add_argument("csv_file", type=Path)
    p.add_argument("--sku-column", default="part_number")
    p.add_argument("--batch-size", type=int, default=50)
    p.add_argument("--out-dir", type=Path, default=Path("data/queue"))
    p.set_defaults(func=prepare)
    args = parser.parse_args()
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
