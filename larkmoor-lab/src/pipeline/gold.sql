-- Gold layer (tasks 2.2a and 2.2b). The specification is docs/gold-tables.md (sections 2, 4 and 5).
-- Built only from bronze. Facts only: no policy limits, ceilings or rebate tiers (ADR-0001).
-- Joins are LEFT JOIN + "not NULL" expectations, so a missing key fails the update instead of dropping rows.
-- Fiscal rule (brief section 3): a week counts in the month, quarter and year of its week_start (a Monday).
-- Column comments are written for Genie: what the column is, its unit, an example.

CREATE OR REFRESH MATERIALIZED VIEW gold_sales_enriched (
  week_start DATE COMMENT 'Monday that starts the sales week, e.g. 2026-08-03. The whole week counts in the month, quarter and year of this date.',
  fiscal_year INT COMMENT 'Financial year = calendar year of week_start, e.g. 2026.',
  fiscal_quarter_num INT COMMENT 'Quarter number 1-4 of week_start.',
  fiscal_quarter STRING COMMENT 'Quarter label of week_start, e.g. Q2 FY2026. Use this to answer questions about a quarter.',
  fiscal_quarter_start DATE COMMENT 'First day of the fiscal quarter, e.g. 2026-04-01. Use to sort quarters.',
  month_start DATE COMMENT 'First day of the month of week_start, e.g. 2026-08-01. Use for monthly questions.',
  month_name STRING COMMENT 'Month of week_start as text, e.g. August 2026.',
  store_id STRING COMMENT 'Store code, e.g. ST-041. ST-058..ST-060 are the Larkmoor Online stores.',
  store_name STRING COMMENT 'Store name, e.g. Pantrywise Express Seattle.',
  retailer STRING COMMENT 'Retail chain of the store; Larkmoor Online for the online stores.',
  region STRING COMMENT 'Sales region of the store: North, South or West.',
  city STRING COMMENT 'City of the store.',
  channel STRING COMMENT 'Retail (partner stores) or E-commerce (Larkmoor Online).',
  format STRING COMMENT 'Store format: Supermarket, Hypermarket, Convenience or Online.',
  is_online_store BOOLEAN COMMENT 'True for the 3 Larkmoor Online stores (channel E-commerce).',
  distributor_id STRING COMMENT 'Distributor that supplies the store, e.g. D01. Online orders count for the distributor that fulfils them.',
  distributor_name STRING COMMENT 'Distributor name, e.g. Northline Distribution.',
  sku STRING COMMENT 'Product code, e.g. LM-SN-01.',
  product_name STRING COMMENT 'Product name, e.g. Kettlebright Sea Salt Kettle Chips.',
  brand STRING COMMENT 'Product brand, e.g. Kettlebright.',
  category STRING COMMENT 'Product category: Snacks, Beverages, Breakfast or Sauces & Spreads.',
  pack_size STRING COMMENT 'Pack size as written on the product, e.g. 150 g or 12 x 355 ml.',
  list_price_usd DECIMAL(6,2) COMMENT 'Current list price per pack in USD.',
  units INT COMMENT 'Packs sold in this store, product and week.',
  gross_revenue_usd DECIMAL(12,2) COMMENT 'Revenue before promotional discounts, USD.',
  discount_usd DECIMAL(12,2) COMMENT 'Promotional discount given, USD. 0 when there was no promotion.',
  net_revenue_usd DECIMAL(12,2) COMMENT 'Revenue after promotional discounts, USD (= gross - discount). Use this for "revenue" unless gross is asked for.',
  promo_id STRING COMMENT 'Promotion that applied, e.g. PR-2026-022; NULL when there was no promotion.',
  is_promo BOOLEAN COMMENT 'True when the row was sold under a promotion.',
  CONSTRAINT product_found EXPECT (category IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT store_found EXPECT (region IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT distributor_found EXPECT (distributor_name IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Gold: one row per store, product and week (165,984 rows), with store, distributor, product and fiscal calendar columns. Main table for sales questions. Revenue is in USD.'
AS SELECT
  s.week_start,
  year(s.week_start) AS fiscal_year,
  quarter(s.week_start) AS fiscal_quarter_num,
  concat('Q', quarter(s.week_start), ' FY', year(s.week_start)) AS fiscal_quarter,
  make_date(year(s.week_start), (quarter(s.week_start) - 1) * 3 + 1, 1) AS fiscal_quarter_start,
  CAST(date_trunc('MONTH', s.week_start) AS DATE) AS month_start,
  date_format(s.week_start, 'MMMM yyyy') AS month_name,
  s.store_id, st.store_name, st.retailer, st.region, st.city, st.channel, st.format,
  st.channel = 'E-commerce' AS is_online_store,
  st.distributor_id, d.distributor_name,
  s.sku, p.product_name, p.brand, p.category, p.pack_size, p.list_price_usd,
  s.units, s.gross_revenue_usd, s.discount_usd, s.net_revenue_usd,
  s.promo_id,
  s.promo_id IS NOT NULL AS is_promo
FROM bronze_sales s
LEFT JOIN bronze_products p ON s.sku = p.sku
LEFT JOIN bronze_stores st ON s.store_id = st.store_id
LEFT JOIN bronze_distributors d ON st.distributor_id = d.distributor_id;

CREATE OR REFRESH MATERIALIZED VIEW gold_revenue_by_period (
  fiscal_year INT COMMENT 'Financial year (calendar year), e.g. 2025.',
  fiscal_quarter_num INT COMMENT 'Quarter number 1-4.',
  fiscal_quarter STRING COMMENT 'Quarter label, e.g. Q2 FY2026.',
  fiscal_quarter_start DATE COMMENT 'First day of the quarter. Use to sort quarters.',
  region STRING COMMENT 'Sales region: North, South or West.',
  category STRING COMMENT 'Product category: Snacks, Beverages, Breakfast or Sauces & Spreads.',
  units BIGINT COMMENT 'Packs sold.',
  gross_revenue_usd DECIMAL(18,2) COMMENT 'Revenue before promotional discounts, USD.',
  discount_usd DECIMAL(18,2) COMMENT 'Promotional discounts, USD.',
  net_revenue_usd DECIMAL(18,2) COMMENT 'Revenue after promotional discounts, USD. Use this for "revenue".',
  promo_net_revenue_usd DECIMAL(18,2) COMMENT 'Part of net revenue sold under a promotion, USD.',
  promo_share_of_net DECIMAL(5,4) COMMENT 'promo_net_revenue_usd / net_revenue_usd, e.g. 0.0850 = 8.5%.',
  sales_rows BIGINT COMMENT 'Number of store-product-week rows summed (for checks).'
)
COMMENT 'Gold: revenue and units by fiscal quarter, region and category (84 rows: 7 quarters x 3 regions x 4 categories, Q1 FY2025 to Q3 FY2026). Sum it for quarter, year or region totals.'
AS SELECT
  fiscal_year, fiscal_quarter_num, fiscal_quarter, fiscal_quarter_start, region, category,
  sum(units) AS units,
  CAST(sum(gross_revenue_usd) AS DECIMAL(18,2)) AS gross_revenue_usd,
  CAST(sum(discount_usd) AS DECIMAL(18,2)) AS discount_usd,
  CAST(sum(net_revenue_usd) AS DECIMAL(18,2)) AS net_revenue_usd,
  CAST(sum(CASE WHEN is_promo THEN net_revenue_usd ELSE 0 END) AS DECIMAL(18,2)) AS promo_net_revenue_usd,
  CAST(sum(CASE WHEN is_promo THEN net_revenue_usd ELSE 0 END) / NULLIF(sum(net_revenue_usd), 0) AS DECIMAL(5,4))
    AS promo_share_of_net,
  count(*) AS sales_rows
FROM gold_sales_enriched
GROUP BY fiscal_year, fiscal_quarter_num, fiscal_quarter, fiscal_quarter_start, region, category;

-- Pack size: "<size> <unit>" or "<count> x <size> <unit>"; unit is g, kg, ml or L.
-- [0-9] instead of \d avoids backslash escaping differences between SQL and regex.
CREATE OR REFRESH MATERIALIZED VIEW gold_products (
  sku STRING COMMENT 'Product code, e.g. LM-SN-01.',
  product_name STRING COMMENT 'Product name.',
  brand STRING COMMENT 'Product brand.',
  category STRING COMMENT 'Product category: Snacks, Beverages, Breakfast or Sauces & Spreads.',
  pack_size STRING COMMENT 'Pack size as written, e.g. 150 g, 1.5 L or 12 x 355 ml.',
  list_price_usd DECIMAL(6,2) COMMENT 'Current list price per pack in USD.',
  launch_date DATE COMMENT 'Date the product was launched. Products launched after 2025-01-06 have no earlier sales.',
  pack_count INT COMMENT 'Number of items in the pack: 12 for "12 x 355 ml", 1 for "150 g".',
  unit_size DECIMAL(10,3) COMMENT 'Size of one item in the stated unit: 355 for "12 x 355 ml", 1.5 for "1.5 L".',
  unit STRING COMMENT 'Unit as written: g, kg, ml or L.',
  base_unit STRING COMMENT 'g for weights (g, kg), ml for volumes (ml, L).',
  total_size_base DECIMAL(12,3) COMMENT 'Whole pack in base units: 4260 (ml) for "12 x 355 ml", 1500 (ml) for "1.5 L", 150 (g) for "150 g".',
  price_per_100_base_usd DECIMAL(10,4) COMMENT 'List price per 100 g or 100 ml, USD. Compares value across pack sizes.',
  CONSTRAINT pack_size_parsed EXPECT (total_size_base > 0) ON VIOLATION FAIL UPDATE
)
COMMENT 'Gold: one row per product (40 rows) with list price, launch date and the pack size split into count, size and unit.'
AS WITH parsed AS (
  SELECT *,
    coalesce(CAST(NULLIF(regexp_extract(pack_size, '^(?:([0-9]+) x )?([0-9.]+) (g|kg|ml|L)$', 1), '') AS INT), 1) AS pack_count,
    CAST(NULLIF(regexp_extract(pack_size, '^(?:([0-9]+) x )?([0-9.]+) (g|kg|ml|L)$', 2), '') AS DECIMAL(10,3)) AS unit_size,
    NULLIF(regexp_extract(pack_size, '^(?:([0-9]+) x )?([0-9.]+) (g|kg|ml|L)$', 3), '') AS unit
  FROM bronze_products
)
SELECT
  sku, product_name, brand, category, pack_size, list_price_usd, launch_date,
  pack_count, unit_size, unit,
  CASE WHEN unit IN ('g', 'kg') THEN 'g' WHEN unit IN ('ml', 'L') THEN 'ml' END AS base_unit,
  CAST(pack_count * unit_size * CASE WHEN unit IN ('kg', 'L') THEN 1000 ELSE 1 END AS DECIMAL(12,3)) AS total_size_base,
  CAST(list_price_usd * 100 / (pack_count * unit_size * CASE WHEN unit IN ('kg', 'L') THEN 1000 ELSE 1 END)
    AS DECIMAL(10,4)) AS price_per_100_base_usd
FROM parsed;

-- Task 2.2b (spec section 4.4): one row per promotion with the facts the trade promotion policy (doc 02) is checked
-- against. The limits themselves (max discount, max duration) are NOT stored; they come from doc 02 at question time.
-- Overlap (doc 02 section 3.3): same sku and region, and the date ranges intersect: a.start <= b.end AND b.start <= a.end.
CREATE OR REFRESH MATERIALIZED VIEW gold_promotions_enriched (
  promo_id STRING COMMENT 'Promotion code, e.g. PR-2026-022.',
  sku STRING COMMENT 'Product on promotion, e.g. LM-BV-04. A promotion covers one product in one region.',
  product_name STRING COMMENT 'Name of the product on promotion.',
  brand STRING COMMENT 'Brand of the product on promotion.',
  category STRING COMMENT 'Category of the product: Snacks, Beverages, Breakfast or Sauces & Spreads. Discount limits are set per category in the trade promotion policy (doc 02).',
  region STRING COMMENT 'Region where the promotion ran: North, South or West.',
  start_date DATE COMMENT 'First day of the promotion (a Monday).',
  end_date DATE COMMENT 'Last day of the promotion (a Sunday), inclusive.',
  discount_pct INT COMMENT 'Discount off list price in percent, e.g. 25 = 25%. Compare with the category limit in doc 02.',
  mechanic STRING COMMENT 'Promotion type, e.g. Temporary price reduction, Multi-buy, Feature and display.',
  duration_days INT COMMENT 'Length in days, both ends included (end_date - start_date + 1), e.g. 42. Compare with the maximum duration in doc 02.',
  duration_weeks INT COMMENT 'Length in whole weeks (duration_days / 7), e.g. 6.',
  start_fiscal_year INT COMMENT 'Financial year of start_date.',
  start_fiscal_quarter_num INT COMMENT 'Quarter number 1-4 of start_date.',
  start_fiscal_quarter STRING COMMENT 'Quarter of start_date, e.g. Q2 FY2026. A promotion belongs to the quarter it starts in (doc 02 section 4).',
  start_fiscal_quarter_start DATE COMMENT 'First day of the start quarter. Use to sort quarters.',
  overlaps_other_promo BOOLEAN COMMENT 'True if another promotion for the same product and region runs on at least one of the same days.',
  overlapping_promo_ids STRING COMMENT 'Comma-separated codes of the overlapping promotions; NULL when there are none.',
  promo_sales_rows BIGINT COMMENT 'Store-week sales rows sold under this promotion.',
  promo_stores BIGINT COMMENT 'Number of stores that sold under this promotion.',
  promo_units BIGINT COMMENT 'Packs sold under this promotion.',
  promo_gross_revenue_usd DECIMAL(18,2) COMMENT 'Revenue before discount under this promotion, USD.',
  promo_discount_usd DECIMAL(18,2) COMMENT 'Discount given under this promotion, USD.',
  promo_net_revenue_usd DECIMAL(18,2) COMMENT 'Revenue after discount under this promotion, USD.',
  CONSTRAINT promo_product_found EXPECT (category IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT duration_positive EXPECT (duration_days >= 1) ON VIOLATION FAIL UPDATE
)
COMMENT 'Gold: one row per promotion (134 rows) with product, category, length in days, start quarter, overlap with other promotions and actual sales. Policy limits are in doc 02, not here.'
AS WITH overlaps AS (
  SELECT a.promo_id,
    count(b.promo_id) AS overlap_count,
    NULLIF(array_join(array_sort(collect_list(b.promo_id)), ', '), '') AS overlapping_promo_ids
  FROM bronze_promotions a
  LEFT JOIN bronze_promotions b
    ON b.sku = a.sku AND b.region = a.region AND b.promo_id <> a.promo_id
    AND a.start_date <= b.end_date AND b.start_date <= a.end_date
  GROUP BY a.promo_id
),
promo_sales AS (
  SELECT promo_id,
    count(*) AS promo_sales_rows,
    count(DISTINCT store_id) AS promo_stores,
    sum(units) AS promo_units,
    CAST(sum(gross_revenue_usd) AS DECIMAL(18,2)) AS promo_gross_revenue_usd,
    CAST(sum(discount_usd) AS DECIMAL(18,2)) AS promo_discount_usd,
    CAST(sum(net_revenue_usd) AS DECIMAL(18,2)) AS promo_net_revenue_usd
  FROM gold_sales_enriched
  WHERE promo_id IS NOT NULL
  GROUP BY promo_id
)
SELECT
  pr.promo_id, pr.sku, p.product_name, p.brand, p.category, pr.region,
  pr.start_date, pr.end_date, pr.discount_pct, pr.mechanic,
  datediff(pr.end_date, pr.start_date) + 1 AS duration_days,
  CAST((datediff(pr.end_date, pr.start_date) + 1) / 7 AS INT) AS duration_weeks,
  year(pr.start_date) AS start_fiscal_year,
  quarter(pr.start_date) AS start_fiscal_quarter_num,
  concat('Q', quarter(pr.start_date), ' FY', year(pr.start_date)) AS start_fiscal_quarter,
  make_date(year(pr.start_date), (quarter(pr.start_date) - 1) * 3 + 1, 1) AS start_fiscal_quarter_start,
  o.overlap_count > 0 AS overlaps_other_promo,
  o.overlapping_promo_ids,
  coalesce(ps.promo_sales_rows, 0) AS promo_sales_rows,
  coalesce(ps.promo_stores, 0) AS promo_stores,
  coalesce(ps.promo_units, 0) AS promo_units,
  coalesce(ps.promo_gross_revenue_usd, 0) AS promo_gross_revenue_usd,
  coalesce(ps.promo_discount_usd, 0) AS promo_discount_usd,
  coalesce(ps.promo_net_revenue_usd, 0) AS promo_net_revenue_usd
FROM bronze_promotions pr
LEFT JOIN gold_products p ON pr.sku = p.sku
LEFT JOIN overlaps o ON pr.promo_id = o.promo_id
LEFT JOIN promo_sales ps ON pr.promo_id = ps.promo_id;

-- Task 2.2b (spec section 4.5): qualifying volume per distributor and quarter, as defined in doc 04 section 4.1:
-- net revenue after promotional discounts for all stores the distributor supplies, INCLUDING the Larkmoor Online
-- orders it fulfils. Retail and online are kept as separate columns so the online share is never missed.
-- Rebate tiers and rates are NOT stored; they come from doc 04 section 4.2 at question time.
CREATE OR REFRESH MATERIALIZED VIEW gold_distributor_quarterly_volume (
  distributor_id STRING COMMENT 'Distributor code, e.g. D01.',
  distributor_name STRING COMMENT 'Distributor name, e.g. Northline Distribution.',
  distributor_region STRING COMMENT 'Home region of the distributor: North, South or West.',
  fiscal_year INT COMMENT 'Financial year (calendar year).',
  fiscal_quarter_num INT COMMENT 'Quarter number 1-4.',
  fiscal_quarter STRING COMMENT 'Quarter label, e.g. Q2 FY2026. Rebates are calculated per quarter.',
  fiscal_quarter_start DATE COMMENT 'First day of the quarter. Use to sort quarters.',
  qualifying_net_revenue_usd DECIMAL(18,2) COMMENT 'Qualifying volume for the volume rebate (doc 04 section 4.1): net revenue, USD, of all stores the distributor supplies, retail plus Larkmoor Online. Use this for rebate questions.',
  retail_net_revenue_usd DECIMAL(18,2) COMMENT 'Part of the qualifying volume from partner retail stores, USD.',
  online_net_revenue_usd DECIMAL(18,2) COMMENT 'Part of the qualifying volume from the Larkmoor Online store the distributor fulfils, USD. It counts toward the rebate.',
  stores_supplied BIGINT COMMENT 'Number of stores (retail and online) with sales in the quarter.',
  CONSTRAINT parts_add_up EXPECT (qualifying_net_revenue_usd = retail_net_revenue_usd + online_net_revenue_usd) ON VIOLATION FAIL UPDATE,
  CONSTRAINT distributor_region_found EXPECT (distributor_region IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Gold: qualifying volume per distributor and fiscal quarter (42 rows: 6 distributors x 7 quarters), split into retail and Larkmoor Online. Rebate tiers are in doc 04, not here.'
AS WITH volume AS (
  SELECT distributor_id, distributor_name, fiscal_year, fiscal_quarter_num, fiscal_quarter, fiscal_quarter_start,
    CAST(sum(net_revenue_usd) AS DECIMAL(18,2)) AS qualifying_net_revenue_usd,
    CAST(sum(CASE WHEN NOT is_online_store THEN net_revenue_usd ELSE 0 END) AS DECIMAL(18,2)) AS retail_net_revenue_usd,
    CAST(sum(CASE WHEN is_online_store THEN net_revenue_usd ELSE 0 END) AS DECIMAL(18,2)) AS online_net_revenue_usd,
    count(DISTINCT store_id) AS stores_supplied
  FROM gold_sales_enriched
  GROUP BY distributor_id, distributor_name, fiscal_year, fiscal_quarter_num, fiscal_quarter, fiscal_quarter_start
)
SELECT
  v.distributor_id, v.distributor_name, d.region AS distributor_region,
  v.fiscal_year, v.fiscal_quarter_num, v.fiscal_quarter, v.fiscal_quarter_start,
  v.qualifying_net_revenue_usd, v.retail_net_revenue_usd, v.online_net_revenue_usd, v.stores_supplied
FROM volume v
LEFT JOIN bronze_distributors d ON v.distributor_id = d.distributor_id;

-- Checks G1, G3, G4, G7 from docs/gold-tables.md section 5. A mismatch fails the update, so CI turns red.
-- (G2, G5 and G6 are the column expectations above.)
CREATE OR REFRESH MATERIALIZED VIEW dq_gold_checks (
  CONSTRAINT check_passes EXPECT (actual = expected) ON VIOLATION FAIL UPDATE
)
COMMENT 'Data quality: gold row counts and revenue totals checked against bronze and the brief.'
AS
SELECT 'G1' AS check_id, 'gold_sales_enriched rows = bronze_sales rows' AS description,
  CAST((SELECT count(*) FROM bronze_sales) AS DECIMAL(18,2)) AS expected,
  CAST((SELECT count(*) FROM gold_sales_enriched) AS DECIMAL(18,2)) AS actual
UNION ALL SELECT 'G3a', 'net revenue: gold_sales_enriched = bronze_sales',
  CAST((SELECT sum(net_revenue_usd) FROM bronze_sales) AS DECIMAL(18,2)),
  CAST((SELECT sum(net_revenue_usd) FROM gold_sales_enriched) AS DECIMAL(18,2))
UNION ALL SELECT 'G3b', 'net revenue: gold_revenue_by_period = bronze_sales',
  CAST((SELECT sum(net_revenue_usd) FROM bronze_sales) AS DECIMAL(18,2)),
  CAST((SELECT sum(net_revenue_usd) FROM gold_revenue_by_period) AS DECIMAL(18,2))
UNION ALL SELECT 'G3c', 'units: gold_revenue_by_period = bronze_sales',
  CAST((SELECT sum(units) FROM bronze_sales) AS DECIMAL(18,2)),
  CAST((SELECT sum(units) FROM gold_revenue_by_period) AS DECIMAL(18,2))
UNION ALL SELECT 'G4a', 'gold_revenue_by_period rows (7 quarters x 3 regions x 4 categories)',
  CAST(84 AS DECIMAL(18,2)), CAST((SELECT count(*) FROM gold_revenue_by_period) AS DECIMAL(18,2))
UNION ALL SELECT 'G4b', 'gold_products rows',
  CAST(40 AS DECIMAL(18,2)), CAST((SELECT count(*) FROM gold_products) AS DECIMAL(18,2))
UNION ALL SELECT 'G3d', 'net revenue: gold_distributor_quarterly_volume = bronze_sales',
  CAST((SELECT sum(net_revenue_usd) FROM bronze_sales) AS DECIMAL(18,2)),
  CAST((SELECT sum(qualifying_net_revenue_usd) FROM gold_distributor_quarterly_volume) AS DECIMAL(18,2))
UNION ALL SELECT 'G4c', 'gold_promotions_enriched rows = bronze_promotions rows (134)',
  CAST(134 AS DECIMAL(18,2)), CAST((SELECT count(*) FROM gold_promotions_enriched) AS DECIMAL(18,2))
UNION ALL SELECT 'G4d', 'gold_distributor_quarterly_volume rows (6 distributors x 7 quarters)',
  CAST(42 AS DECIMAL(18,2)), CAST((SELECT count(*) FROM gold_distributor_quarterly_volume) AS DECIMAL(18,2))
UNION ALL SELECT 'G7a', 'promotion net revenue: gold_promotions_enriched = promotional rows of gold_sales_enriched',
  CAST((SELECT sum(net_revenue_usd) FROM gold_sales_enriched WHERE is_promo) AS DECIMAL(18,2)),
  CAST((SELECT sum(promo_net_revenue_usd) FROM gold_promotions_enriched) AS DECIMAL(18,2))
UNION ALL SELECT 'G7b', 'promotional sales rows: gold_promotions_enriched = gold_sales_enriched',
  CAST((SELECT count(*) FROM gold_sales_enriched WHERE is_promo) AS DECIMAL(18,2)),
  CAST((SELECT sum(promo_sales_rows) FROM gold_promotions_enriched) AS DECIMAL(18,2));
