# Cloudflare queue storage (not deployed)

This Worker is a private queue-storage API only. It does not contact OffroadEq, log in, scrape, create quotes/orders, or update Amoot.

## Required bindings
- KV namespace binding: `AMOOT_RESULTS` -> the dedicated `AMOOT_OFFROADEQ_RESULTS` namespace.
- Secret: `RUNNER_ADMIN_TOKEN` -> a newly generated random admin token. Do not reuse the OffroadEq session token.

## Endpoints
- `GET /health` — public health check; exposes no stored data.
- `POST /v1/jobs` — create job metadata; authenticated.
- `PUT /v1/jobs/{job_id}/batches/{batch_no}` — store up to 50 SKUs per batch; authenticated.
- `GET /v1/jobs/{job_id}` — batch counts only; authenticated.
- `GET /v1/jobs/{job_id}/batches/{batch_no}` — read one private batch; authenticated.

All data endpoints require `Authorization: Bearer <RUNNER_ADMIN_TOKEN>`.
The Worker returns 401 until the secret is configured. Do not deploy with the secret missing if private endpoints are expected to work.

## Data model
One KV value per batch (up to 50 SKUs) plus one job metadata value. This avoids one KV write per SKU. KV is eventually consistent; it is not a transactional database. Do not run concurrent writers for the same job/batch. Keep an independent private source CSV for recovery.

## Deployment status
Source only. Not deployed and not connected to the OffroadEq probe Worker. The dedicated KV namespace is not modified by this source file.

## Local uploader
`upload_queue.py` uploads prepared batch files from a private local folder to this Worker. It prompts for `RUNNER_ADMIN_TOKEN` without echoing it, unless the environment variable is set. Do not put the token in shell history or commit it.

```bash
python cloudflare/upload_queue.py data/queue --job-id amoot-initial-20261211
```

The uploader is restart-friendly: if the job already exists with the same batch count, it overwrites the same batch keys safely. It retries transient HTTP 429/5xx and network errors. It uploads only the private SKU queue; it does not contact OffroadEq.
