#!/usr/bin/env python3
"""Safe validation entry point; does not contact OffroadEq or modify Amoot data."""

import argparse
import csv
import sys
from pathlib import Path

def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a private Amoot SKU CSV.")
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--sku-column", default="part_number")
    args = parser.parse_args()

    if not args.csv_file.is_file():
        print(f"FAIL: input file not found: {args.csv_file}", file=sys.stderr)
        return 2

    with args.csv_file.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or args.sku_column not in reader.fieldnames:
            print(f"FAIL: required column '{args.sku_column}' is missing", file=sys.stderr)
            return 2
        total = valid = 0
        for row in reader:
            total += 1
            if (row.get(args.sku_column) or "").strip():
                valid += 1

    print(f"PASS: rows={total}, rows_with_sku={valid}, rows_without_sku={total-valid}")
    return 0 if valid else 1

if __name__ == "__main__":
    raise SystemExit(main())
