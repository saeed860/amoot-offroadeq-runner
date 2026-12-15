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


def money(text):
    m = PRICE_RE.search(text or "")
    return float(m.group(1).replace(",", "")) if m else None


def norm(value):
    return re.sub(r"\s+", "", (value or "")).upper()


def parse_page(page):
    raw = page.get("pageText") or ""
    lines = [x.strip() for x in raw.replace("\r", "").split("\n")]
    lines = [x for x in lines if x]
    searched = norm(page.get("sku"))
    current_sku = searched
    description = ""
    oem = None
    offers = []
    current = None

    def flush():
        nonlocal current
        if not current:
            return
        price = current.get("unitPriceUSD")
        qty = current.get("quantity")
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
            m = re.match(r"Part Variant:\s*([^,]+),?\s*(.*)$", line, re.I)
            if m:
                current_sku = norm(m.group(1))
                description = m.group(2).strip()
            oem = None
            continue

        # The live search page displays its main result as "SKU, DESCRIPTION".
        if line.lower().startswith("oem list price:") and oem is None:
            # Main header is usually the first non-navigation line ending before weight.
            for prev in reversed(lines[:i]):
                m = re.match(r"^([A-Za-z0-9][A-Za-z0-9.-]{2,}),\s*(.+)$", prev)
                if m:
                    if norm(m.group(1)) == searched:
                        current_sku = searched
                        description = m.group(2).strip()
                    break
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
            m = QTY_RE.search(lines[i + 1] if i + 1 < len(lines) else "")
            current["quantity"] = int(m.group(1).replace(",", "")) if m else None
            flush()

    flush()
    return offers


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path, help="private offroadeq-search-results.json")
    p.add_argument("--out-dir", type=Path, default=Path("data/offroadeq-parsed"))
    a = p.parse_args()
    pages = json.loads(a.input.read_text(encoding="utf-8"))
    if not isinstance(pages, list):
        raise ValueError("input must be a JSON array of captured search pages")

    all_offers = []
    blank_pages = []
    statuses = {}
    for page in pages:
        if not isinstance(page, dict):
            continue
        sku = norm(page.get("sku"))
        text = page.get("pageText") or ""
        if not text.strip():
            blank_pages.append(sku)
        status = page.get("status", "UNCLASSIFIED")
        statuses[status] = statuses.get(status, 0) + 1
        all_offers.extend(parse_page(page))

    # Deduplicate exact repeated capture rows without merging distinct warehouses/offers.
    unique = {}
    for row in all_offers:
        key = tuple(str(row.get(k, "")) for k in (
            "searchedSku", "partNumber", "condition", "unitPriceUSD",
            "quantity", "warehouse", "sourceUrl"
        ))
        unique[key] = row
    offers = list(unique.values())

    a.out_dir.mkdir(parents=True, exist_ok=True)
    json_path = a.out_dir / "offroadeq-offers.json"
    csv_path = a.out_dir / "offroadeq-offers.csv"
    summary_path = a.out_dir / "offroadeq-parse-summary.json"
    json_path.write_text(json.dumps(offers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = ["searchedSku", "partNumber", "description", "condition", "unitPriceUSD",
              "quantity", "warehouse", "oemListPriceUSD", "sourceUrl", "source"]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(offers)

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
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: parsed local capture; no network or Amoot writes")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs: {json_path}, {csv_path}, {summary_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(2)
