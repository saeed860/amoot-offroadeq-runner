const json = (body, status = 200) => new Response(JSON.stringify(body), {
  status,
  headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" }
});

const safeId = (value) => /^[a-zA-Z0-9_-]{1,64}$/.test(value);
const safeSku = (value) => typeof value === "string" && /^[A-Za-z0-9._-]{1,64}$/.test(value.trim());

async function authorized(request, env) {
  const expected = env.RUNNER_ADMIN_TOKEN;
  if (!expected) return false;
  const supplied = request.headers.get("authorization") || "";
  const actual = supplied.startsWith("Bearer ") ? supplied.slice(7) : "";
  if (!actual || actual.length !== expected.length) return false;
  let diff = 0;
  for (let i = 0; i < expected.length; i++) diff |= actual.charCodeAt(i) ^ expected.charCodeAt(i);
  return diff === 0;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === "GET" && url.pathname === "/health") {
      return json({ ok: true, service: "amoot-offroadeq-queue", mode: "storage-only" });
    }
    if (!url.pathname.startsWith("/v1/")) return json({ error: "not_found" }, 404);
    if (!(await authorized(request, env))) return json({ error: "unauthorized" }, 401);
    if (!env.AMOOT_RESULTS) return json({ error: "storage_not_bound" }, 503);

    if (request.method === "POST" && url.pathname === "/v1/jobs") {
      let body;
      try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
      const jobId = body?.job_id;
      const expectedBatches = body?.expected_batches;
      if (!safeId(jobId) || !Number.isInteger(expectedBatches) || expectedBatches < 1 || expectedBatches > 1000) {
        return json({ error: "invalid_job_metadata" }, 400);
      }
      const key = `amoot:v1:job:${jobId}:meta`;
      if (await env.AMOOT_RESULTS.get(key)) return json({ error: "job_exists" }, 409);
      await env.AMOOT_RESULTS.put(key, JSON.stringify({
        job_id: jobId, expected_batches: expectedBatches, created_at: new Date().toISOString(),
        mode: "queue-only", status: "prepared"
      }));
      return json({ ok: true, job_id: jobId, expected_batches: expectedBatches }, 201);
    }

    const match = url.pathname.match(/^\\/v1\\/jobs\\/([a-zA-Z0-9_-]{1,64})(?:\\/batches\\/(\\d{1,4}))?$/);
    if (!match) return json({ error: "not_found" }, 404);
    const [, jobId, batchText] = match;
    const metaKey = `amoot:v1:job:${jobId}:meta`;
    const metaRaw = await env.AMOOT_RESULTS.get(metaKey);
    if (!metaRaw) return json({ error: "job_not_found" }, 404);

    if (request.method === "PUT" && batchText) {
      const batchNo = Number(batchText);
      let body;
      try { body = await request.json(); } catch { return json({ error: "invalid_json" }, 400); }
      if (!Number.isInteger(batchNo) || batchNo < 1) return json({ error: "invalid_batch_number" }, 400);
      const meta = JSON.parse(metaRaw);
      if (batchNo > meta.expected_batches) return json({ error: "batch_out_of_range" }, 400);
      if (!Array.isArray(body?.skus) || body.skus.length < 1 || body.skus.length > 50 ||
          !body.skus.every(s => safeSku(s))) return json({ error: "invalid_sku_batch_max_50" }, 400);
      const skus = body.skus.map(s => s.trim().toUpperCase());
      if (new Set(skus).size !== skus.length) return json({ error: "duplicate_sku_in_batch" }, 400);
      const key = `amoot:v1:job:${jobId}:batch:${String(batchNo).padStart(4, "0")}`;
      await env.AMOOT_RESULTS.put(key, JSON.stringify({
        batch: batchNo, count: skus.length, status: "queued", skus,
        updated_at: new Date().toISOString()
      }));
      return json({ ok: true, job_id: jobId, batch: batchNo, count: skus.length }, 201);
    }

    if (request.method === "GET" && batchText) {
      const batchNo = Number(batchText);
      const key = `amoot:v1:job:${jobId}:batch:${String(batchNo).padStart(4, "0")}`;
      const value = await env.AMOOT_RESULTS.get(key);
      return value ? json(JSON.parse(value)) : json({ error: "batch_not_found" }, 404);
    }

    if (request.method === "GET" && !batchText) {
      const meta = JSON.parse(metaRaw);
      const listed = await env.AMOOT_RESULTS.list({ prefix: `amoot:v1:job:${jobId}:batch:`, limit: 1000 });
      return json({
        ...meta, stored_batches: listed.keys.length,
        queued_batches: listed.keys.length,
        remaining_batches: Math.max(0, meta.expected_batches - listed.keys.length)
      });
    }
    return json({ error: "method_not_allowed" }, 405);
  }
};
