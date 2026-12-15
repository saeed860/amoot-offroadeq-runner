#!/usr/bin/env python3
"""Parse locally captured OffroadEq search-page text into a report-only offer feed.

No network access, credentials, Amoot writes, or price selection.
Keeps every warehouse/condition offer separate; OEM list price is reference only.
"""
import argparse
import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

PRICE_RE = re.compile(r"\$\s*([\d,]+(?:\.\d{1,2})?)")
QTY_RE = re.compile(r"([\d,]+)\s+available", re.I)
HEADER_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9.-]{2,}),\s*(.+)$")


def money(text):
    match = PRICE_RE.search(text or "")
    return float(match.group(1).replace(",", "")) if match else None


def norm(value):
    return re.sub(r"\s+", "", (value or "")).upper()


def parse_page(page):
    lines = [x.strip() for x in (page.get("pageText") or "").replace("\r", "").split("\n")]
    lines = [x for x in lines if x]
    searched = norm(page.get("sku"))
    current_sku, description = searched, ""
    oem, current, offers = None, None, []

    # Resolve the main result header once, before processing any variants.
    for line in lines:
        match = HEADER_RE.match(line)
        if match and norm(match.group(1)) == searched:
            description = match.group(2).strip()
            break

    def flush():
        nonlocal current
        if not current:
            return
        price, qty = current.get("unitPriceUSD"), current.get("quantity")
        if price is not None and price > 0 and qty is not None and qty > 0:
            offers.append({
                "searchedSku": searched,
                "partNumber": current_sku,
                "description": description,
                "condition": current.get("condition", ""),
                "unitPriceUSD": price,
                "quantity": qty,
                "warehouse": current.get("location", ""),
                "oemListPriceUSD": oem,
                "sourceUrl": page.get("url", ""),
                "source": "OffroadEq"
            })
        current = None

    for i, line in enumerate(lines):
        if line.lower().startswith("part variant:"):
            flush()
            match = re.match(r"Part Variant:\s*([^,]+),?\s*(.*)$", line, re.I)
            if match:
                current_sku = norm(match.group(1))
                description = match.group(2).strip()
            else:
                current_sku = searched
                description = ""
            oem = None
            continue

        if line.lower().startswith("oem list price:"):
            oem = money(line)
            continue

        if line == "Location":
            flush()
            current = {"location": lines[i + 1] if i + 1 < len(lines) else ""}
            continue
        if not current:
            continue
        if line == "Condition":
            current["condition"] = lines[i + 1] if i + 1 < len(lines) else ""
        elif line == "Unit Price":
            current["unitPriceUSD"] = money(lines[i + 1] if i + 1 < len(lines) else "")
        elif line == "Inventory":
            match = QTY_RE.search(lines[i + 1] if i + 1 < len(lines) else "")
            current["quantity"] = int(match.group(1).replace(",", "")) if match else None
            flush()

    flush()
    return offers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="private offroadeq-search-results.json")
    parser.add_argument("--out-dir", type=Path, default=Path("data/offroadeq-parsed"))
    args = parser.parse_args()
    pages = json.loads(args.input.read_text(encoding="utf-8"))
    if not isinstance(pages, list):
        raise ValueError("input must be a JSON array of captured search pages")

    offers, blank_pages, statuses = [], [], {}
    for page in pages:
        if not isinstance(page, dict):
            continue
        sku = norm(page.get("sku"))
        if not (page.get("pageText") or "").strip():
            blank_pages.append(sku)
        status = page.get("status", "UNCLASSIFIED")
        statuses[status] = statuses.get(status, 0) + 1
        offers.extend(parse_page(page))

    unique = {}
    for row in offers:
        key = tuple(str(row.get(k, "")) for k in (
            "searchedSku", "partNumber", "condition", "unitPriceUSD",
            "quantity", "warehouse", "sourceUrl"
        ))
        unique[key] = row
    offers = list(unique.values())

    args.out_dir.mkdir(parents=True, exist_ok=True)
    fields = ["searchedSku", "partNumber", "description", "condition", "unitPriceUSD",
              "quantity", "warehouse", "oemListPriceUSD", "sourceUrl", "source"]
    with (args.out_dir / "offroadeq-offers.json").open("w", encoding="utf-8") as f:
        json.dump(offers, f, ensure_ascii=False, indent=2)
        f.write("\n")
    with (args.out_dir / "offroadeq-offers.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(offers)

    # Adapter format consumed by reconcile_prices.py. Every warehouse offer
    # remains a separate row; reconciliation flags multi-offer SKUs as ambiguous.
    feed_fields = ["sku", "price", "quantity", "currency", "warehouse",
                   "condition", "searched_sku", "source_url"]
    with (args.out_dir / "reconciliation-feed.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=feed_fields)
        writer.writeheader()
        for offer in offers:
            writer.writerow({
                "sku": offer["partNumber"],
                "price": offer["unitPriceUSD"],
                "quantity": offer["quantity"],
                "currency": "USD",
                "warehouse": offer["warehouse"],
                "condition": offer["condition"],
                "searched_sku": offer["searchedSku"],
                "source_url": offer["sourceUrl"]
            })

    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "captured_pages": len(pages),
        "pages_with_text": len(pages) - len(blank_pages),
        "blank_pages": len(blank_pages),
        "blank_page_skus": blank_pages,
        "captured_statuses": statuses,
        "valid_in_stock_offer_rows": len(offers),
        "unique_searched_skus_with_offers": len({x["searchedSku"] for x in offers}),
        "distinct_part_numbers_in_offers": len({x["partNumber"] for x in offers}),
        "variant_offer_rows": sum(x["partNumber"] != x["searchedSku"] for x in offers),
        "selection_policy": "NOT_SELECTED; all eligible warehouse offers retained separately",
        "oem_list_price_used_as_offer": False,
        "applied_to_amoot": False
    }
    (args.out_dir / "offroadeq-parse-summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: parsed local capture; no network or Amoot writes")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs: {args.out_dir}/offroadeq-offers.json, offroadeq-offers.csv, reconciliation-feed.csv, offroadeq-parse-summary.json")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(2)
