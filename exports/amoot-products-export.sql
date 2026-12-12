-- Run in Supabase SQL Editor, then export the result as CSV.
-- Read-only. Excludes personal/customer data and exports only product pricing fields.
select
  sku,
  price_irr,
  price_usd,
  price_amount,
  price_currency,
  stock,
  price_status,
  price_checked_at
from public.products
where sku is not null
  and btrim(sku) <> ''
order by sku;
