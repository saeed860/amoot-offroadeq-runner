#!/usr/bin/env python3
"""Offline Amoot price reconciliation. Produces proposals only; never writes to Amoot."""
import argparse
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path


def norm_sku(value):
    return re.sub(r"\\s+", "", (value or "").strip()).upper()


def decimal_value(value, field):
    raw = (value or "").strip().replace(",", "").replace("$", "").replace("€", "")
    if not raw:
        raise ValueError(f"empty {field}")
    try:
        number = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"invalid {field}: {value!r}") from exc
    if not number.is_finite():
        raise ValueError(f"non-finite {field}")
    return number


def read_csv(path, required):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"{path}: missing CSV header")
        missing = [c for c in required if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"{path}: missing columns {missing}; found {reader.fieldnames}")
        return list(reader)


def write_csv(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def reconcile(a):
    if not a.amoot_csv.is_file() or not a.feed_csv.is_file():
        raise ValueError("both Amoot export CSV and price feed CSV must exist")
    markup = decimal_value(a.markup, "markup")
    if markup <= 0:
        raise ValueError("markup must be greater than zero")
    rate = decimal_value(a.usdt_irr_rate, "USDT/IRR rate") if a.usdt_irr_rate else None
    if rate is not None and rate <= 0:
        raise ValueError("USDT/IRR rate must be greater than zero")

    amoot_rows = read_csv(a.amoot_csv, [a.amoot_sku_column])
    feed_rows = read_csv(a.feed_csv, [a.feed_sku_column, a.price_column, a.qty_column, a.currency_column])

    amoot_index = defaultdict(list)
    for row in amoot_rows:
        sku = norm_sku(row.get(a.amoot_sku_column))
        if sku:
            amoot_index[sku].append(row)

    feed_index = defaultdict(list)
    rejected = []
    feed_skus = set()
    for line, row in enumerate(feed_rows, start=2):
        sku = norm_sku(row.get(a.feed_sku_column))
        if not sku:
            rejected.append({"line": line, "sku": "", "reason": "empty SKU"})
            continue
        feed_skus.add(sku)
        try:
            qty = decimal_value(row.get(a.qty_column), "quantity")
            price = decimal_value(row.get(a.price_column), "price")
            currency = (row.get(a.currency_column) or "").strip().upper()
            if qty <= 0:
                continue
            if price <= 0:
                raise ValueError("price must be greater than zero")
            if currency not in ("USD", "USDT", "IRR", "IRT", "TOMAN", "TOMANS"):
                raise ValueError(f"unsupported currency: {currency or '(empty)'}")
            feed_index[sku].append({"line": line, "price": price, "qty": qty, "currency": currency})
        except ValueError as exc:
            rejected.append({"line": line, "sku": sku, "reason": str(exc)})

    proposals, missing, ambiguous, out_of_stock, duplicate_amoot = [], [], [], [], []
    needs_rate = False
    for sku in sorted(feed_skus):
        offers = feed_index.get(sku, [])
        catalog = amoot_index.get(sku, [])
        if not catalog:
            missing.append({"sku": sku, "eligible_offers": len(offers), "reason": "not found in Amoot export"})
            continue
        if len(catalog) > 1:
            duplicate_amoot.append({"sku": sku, "amoot_rows": len(catalog), "reason": "SKU is duplicated in Amoot export"})
            continue
        if not offers:
            out_of_stock.append({"sku": sku, "reason": "no valid in-stock offer"})
            continue
        if len(offers) > 1:
            ambiguous.append({
                "sku": sku, "offer_count": len(offers),
                "offer_lines": ";".join(str(x["line"]) for x in offers),
                "reason": "multiple eligible offers; selection policy not configured"
            })
            continue
        offer = offers[0]
        currency = offer["currency"]
        base = offer["price"] * markup
        if currency in ("USD", "USDT"):
            needs_rate = True
            if rate is None:
                continue
            proposed = base * rate
            formula = f"{currency} offer x {markup} x USDT/IRR {rate}"
        elif currency == "IRR":
            proposed = base
            formula = f"IRR offer x {markup}"
        else:
            proposed = base * Decimal(10)  # IRT/Toman to IRR
            formula = f"Toman offer x {markup} x 10"
        proposed = proposed.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        proposals.append({
            "sku": sku, "current_amoot_price": catalog[0].get(a.amoot_price_column, "") if a.amoot_price_column else "",
            "source_price": str(offer["price"]), "source_currency": currency,
            "source_quantity": str(offer["qty"]), "source_line": offer["line"],
            "markup": str(markup), "usdt_irr_rate": str(rate) if currency in ("USD", "USDT") and rate else "",
            "proposed_price_irr": str(proposed), "calculation": formula,
            "status": "PROPOSAL_ONLY_NOT_APPLIED"
        })

    if needs_rate and rate is None:
        print("NOTICE: USD/USDT offers found. Re-run with --usdt-irr-rate using a verified current rate; USD proposals were withheld.", file=sys.stderr)

    out = a.out_dir
    out.mkdir(parents=True, exist_ok=True)
    fields = ["sku", "current_amoot_price", "source_price", "source_currency", "source_quantity",
              "source_line", "markup", "usdt_irr_rate", "proposed_price_irr", "calculation", "status"]
    write_csv(out / "proposed-updates.csv", proposals, fields)
    write_csv(out / "missing-from-amoot.csv", missing, ["sku", "eligible_offers", "reason"])
    write_csv(out / "ambiguous-offers.csv", ambiguous, ["sku", "offer_count", "offer_lines", "reason"])
    write_csv(out / "out-of-stock.csv", out_of_stock, ["sku", "reason"])
    write_csv(out / "duplicate-amoot-skus.csv", duplicate_amoot, ["sku", "amoot_rows", "reason"])
    write_csv(out / "rejected-feed-rows.csv", rejected, ["line", "sku", "reason"])
    summary = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "amoot_input": a.amoot_csv.name, "feed_input": a.feed_csv.name,
        "amoot_rows": len(amoot_rows), "feed_rows": len(feed_rows),
        "matched_price_proposals": len(proposals), "missing_from_amoot": len(missing),
        "ambiguous_multiple_offers": len(ambiguous), "out_of_stock_or_invalid_offer": len(out_of_stock),
        "duplicate_amoot_skus": len(duplicate_amoot), "rejected_feed_rows": len(rejected),
        "markup": str(markup), "usdt_irr_rate": str(rate) if rate else None,
        "usd_proposals_withheld_without_rate": bool(needs_rate and rate is None),
        "applied_to_amoot": False, "status": "REPORT_ONLY"
    }
    (out / "reconciliation-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: offline reconciliation completed")
    for k in ("matched_price_proposals", "missing_from_amoot", "ambiguous_multiple_offers",
              "out_of_stock_or_invalid_offer", "duplicate_amoot_skus", "rejected_feed_rows"):
        print(f"{k}={summary[k]}")
    print(f"Reports: {out.resolve()}")
    print("SAFETY: no network requests and no Amoot database writes were made.")
    return 0


def main():
    p = argparse.ArgumentParser(description="Offline, report-only Amoot price reconciliation")
    p.add_argument("amoot_csv", type=Path, help="private Amoot product export CSV")
    p.add_argument("feed_csv", type=Path, help="approved supplier price feed CSV")
    p.add_argument("--amoot-sku-column", default="sku")
    p.add_argument("--amoot-price-column", default="price")
    p.add_argument("--feed-sku-column", default="sku")
    p.add_argument("--price-column", default="price")
    p.add_argument("--qty-column", default="quantity")
    p.add_argument("--currency-column", default="currency")
    p.add_argument("--markup", default="1.65")
    p.add_argument("--usdt-irr-rate", default=None, help="verified current USDT/IRR rate; required to calculate USD/USDT proposals")
    p.add_argument("--out-dir", type=Path, default=Path("data/reconciliation"))
    a = p.parse_args()
    try:
        return reconcile(a)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
