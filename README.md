# Amoot OffroadEq Runner

Public, data-safe code repository for preparing and validating Amoot's private price-research queue.

## Security boundary
- This repository is public. Never commit credentials, session cookies, access tokens, customer data, Amoot product exports, SKU lists, or extracted prices.
- Keep source CSVs, generated queues, manifests, and results on a private device or approved private storage.
- Runtime credentials belong only in approved secret storage; never print them.
- Use only an access method explicitly approved by OffroadEq.
- Never create quotes, carts, orders, checkouts, or transactions.

## Implemented capability
The `prepare` command works entirely offline:
- Reads a private Amoot CSV.
- Normalizes part numbers and removes duplicate SKUs.
- Splits unique SKUs into numbered batches (default 50).
- Writes a private manifest with row counts and queued statuses.
- Makes no network requests and does not update Amoot.

Example (run locally; never upload the CSV or output directory):
```bash
python runner.py prepare /path/to/private-amoot.csv --sku-column part_number --batch-size 50 --out-dir data/queue
```
Generated `data/` files are ignored by Git.

## Future approved adapter rules
- Only offers with quantity greater than zero are eligible.
- OEM/list price is reference information, not a purchasable offer.
- Existing Amoot products: update price only. Missing products: report only; do not create them.
- Proposed calculation: eligible offer price × 1.65, then USD × approved daily USDT/IRR rate.
- Do not apply or publish prices until offer-selection policy and destination are configured.

## Not enabled
No OffroadEq requests, login automation, scraping, quote operations, or Amoot writes are implemented. Add an approved integration contract before enabling retrieval.

## Offline price reconciliation (report-only)

`reconcile_prices.py` compares a private Amoot product export with a locally supplied/approved price-feed CSV. It is fully offline and **never writes to Amoot**.

Default columns:
- Amoot export: `sku` (optional current price column: `price`)
- Price feed: `sku`, `price`, `quantity`, `currency`

Example:
```bash
python reconcile_prices.py /path/to/private-amoot-export.csv /path/to/approved-price-feed.csv \
  --amoot-sku-column sku --amoot-price-column price \
  --feed-sku-column sku --price-column price --qty-column quantity --currency-column currency \
  --markup 1.65 --usdt-irr-rate VERIFIED_CURRENT_RATE
```

Replace `VERIFIED_CURRENT_RATE` with a rate you have independently verified for the day; do not use a stale or guessed rate. If the feed contains USD/USDT offers and no rate is supplied, those price proposals are withheld. IRR offers are multiplied by the markup; Toman/IRT offers are multiplied by the markup and 10 to produce IRR.

Rules:
- Only positive-quantity, positive-price offers are eligible.
- More than one eligible offer for a SKU is reported as ambiguous; no lowest/average offer is chosen.
- Existing Amoot SKUs get a proposal only. Missing SKUs, duplicate Amoot SKUs, out-of-stock rows, and rejected feed rows are separated into their own reports.
- Proposed price = eligible offer × 1.65; USD/USDT is then multiplied by the supplied verified USDT/IRR rate.
- No prices are published or applied. Review `data/reconciliation/` before any separate approval or implementation.

Outputs: `proposed-updates.csv`, `missing-from-amoot.csv`, `ambiguous-offers.csv`, `out-of-stock.csv`, `duplicate-amoot-skus.csv`, `rejected-feed-rows.csv`, and `reconciliation-summary.json`. All generated data stays local and is ignored by Git.
