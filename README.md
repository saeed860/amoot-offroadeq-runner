# Amoot OffroadEq Runner

Private-data-safe automation scaffold for Amoot's approved OffroadEq price research.

## Security boundary
- This repository is public. Never commit credentials, session cookies, access tokens, customer data, Amoot product exports, SKU lists, or extracted prices.
- Runtime credentials belong in GitHub Actions Secrets or Cloudflare Worker Secrets.
- Product inputs and price results must stay in the approved private storage.
- The runner must use only the access method and API/interface explicitly approved by OffroadEq.
- It must never create quotes, carts, orders, checkouts, or transactions.

## Intended processing rules
- Input is Amoot's private product list; it is not stored in this repository.
- Only offers with quantity greater than zero are eligible.
- OEM/list price is reference information, not a purchasable offer.
- Existing Amoot products: update price only. Missing products: report only; do not create them.
- Proposed formula: offer price × 1.65, then convert USD to IRR using the approved daily USDT/IRR source.
- Do not publish or apply prices until the offer-selection policy and output destination are configured.

## Current status
Scaffold only. No OffroadEq requests are made by this repository yet. Add the approved integration contract before enabling scheduled execution.
