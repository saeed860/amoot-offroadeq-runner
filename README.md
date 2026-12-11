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
