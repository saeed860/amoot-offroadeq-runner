# Cloudflare queue storage

The deployed Worker is a private queue-storage API. It stores Amoot SKU batches in the dedicated KV namespace; it does not contact supplier sites or write prices/products into Amoot.

## Deployed resources
- Worker: `https://amoot-offroadeq-runner.i-am-saeed4700.workers.dev`
- KV binding: `AMOOT_RESULTS`
- Secret: `RUNNER_ADMIN_TOKEN`

## Endpoints
- `GET /health` — public health check; exposes no stored data.
- `POST /v1/jobs` — create job metadata; authenticated.
- `PUT /v1/jobs/{job_id}/batches/{batch_no}` — store up to 50 SKUs per batch; authenticated.
- `GET /v1/jobs/{job_id}` — batch counts only; authenticated.
- `GET /v1/jobs/{job_id}/batches/{batch_no}` — read one private batch; authenticated.

All data endpoints require `Authorization: Bearer <RUNNER_ADMIN_TOKEN>`.
Enter the admin token only at a secure local prompt or via a protected environment variable. Never commit it or paste it into chat.

## Current Amoot catalog queue
The queue was populated from `public.products` in the Amoot Supabase project on 2026-12-12:
- 10,043 unique SKUs
- 11 sequential packages: ten packages of 1,000 and one package of 43
- 201 batches total; each batch contains at most 50 SKUs
- 212 KV records including 11 package metadata records
- Cloudflare bulk write confirmed 212 successful keys and zero failed keys
- Read-back verification confirmed all 11 package metadata records and all 201 batch keys

Job IDs: `amoot-cat-20261212-01` through `amoot-cat-20261212-11`.

## Verify and export the private queue

This command downloads the stored SKU batches, checks per-batch counts and duplicate SKUs across all packages, and writes private local text files plus a manifest. It performs no supplier lookups and no Amoot database writes.

```bash
python cloudflare/verify_queue.py
```

The script prompts for `RUNNER_ADMIN_TOKEN` without echoing it. Output defaults to `data/cloudflare-verified/`, which is ignored by Git.

## Security and processing rules
- Keep SKU exports, manifests, credentials, cookies, and result files private.
- The Worker is storage-only. Queue status means “stored/queued”, not “price lookup completed”.
- Do not create quotes, carts, orders, checkouts, or transactions.
- Existing Amoot products should be updated only after an approved data source, offer-selection policy, and price validation are configured. Missing products are report-only unless separately authorized.
- Proposed pricing formula: eligible offer price × 1.65, then USD × the approved daily USDT/IRR rate. Do not apply or publish prices until the source and policy are configured.
