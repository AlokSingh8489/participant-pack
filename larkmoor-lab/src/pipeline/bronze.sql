-- Task 2.1: bronze layer. A 1:1 load of each source CSV from the raw volume, with explicit types and no logic.
-- Materialized views: every pipeline update recomputes them from the files (idempotent; seconds at this size).
-- ${source_volume_path} comes from the pipeline configuration (bundle variable, ADR-0002).
-- mode => 'FAILFAST' makes any value that does not fit its type fail the update instead of becoming NULL.

CREATE OR REFRESH MATERIALIZED VIEW bronze_sales (
  CONSTRAINT keys_present EXPECT (week_start IS NOT NULL AND store_id IS NOT NULL AND sku IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT net_is_gross_minus_discount EXPECT (net_revenue_usd = gross_revenue_usd - discount_usd) ON VIOLATION FAIL UPDATE
)
COMMENT 'Bronze: sales.csv as loaded. One row per store, product (sku) and week (week_start, a Monday). Source of truth for units and revenue.'
AS SELECT
  week_start, store_id, sku, units, gross_revenue_usd, discount_usd, net_revenue_usd,
  NULLIF(promo_id, '') AS promo_id
FROM read_files(
  '${source_volume_path}/tables/sales.csv',
  format => 'csv', header => true, mode => 'FAILFAST',
  schema => 'week_start DATE, store_id STRING, sku STRING, units INT, gross_revenue_usd DECIMAL(12,2), discount_usd DECIMAL(12,2), net_revenue_usd DECIMAL(12,2), promo_id STRING'
);

CREATE OR REFRESH MATERIALIZED VIEW bronze_products (
  CONSTRAINT sku_present EXPECT (sku IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Bronze: products.csv as loaded. One row per product (sku) with list price per pack in USD.'
AS SELECT sku, product_name, brand, category, pack_size, list_price_usd, launch_date
FROM read_files(
  '${source_volume_path}/tables/products.csv',
  format => 'csv', header => true, mode => 'FAILFAST',
  schema => 'sku STRING, product_name STRING, brand STRING, category STRING, pack_size STRING, list_price_usd DECIMAL(6,2), launch_date DATE'
);

CREATE OR REFRESH MATERIALIZED VIEW bronze_stores (
  CONSTRAINT store_and_distributor_present EXPECT (store_id IS NOT NULL AND distributor_id IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Bronze: stores.csv as loaded. 57 partner stores and 3 Larkmoor Online stores, each with region, channel and supplying distributor.'
AS SELECT store_id, store_name, retailer, region, city, channel, format, distributor_id, opened_date
FROM read_files(
  '${source_volume_path}/tables/stores.csv',
  format => 'csv', header => true, mode => 'FAILFAST',
  schema => 'store_id STRING, store_name STRING, retailer STRING, region STRING, city STRING, channel STRING, format STRING, distributor_id STRING, opened_date DATE'
);

CREATE OR REFRESH MATERIALIZED VIEW bronze_promotions (
  CONSTRAINT dates_in_order EXPECT (start_date <= end_date) ON VIOLATION FAIL UPDATE
)
COMMENT 'Bronze: promotions.csv as loaded. One row per promotion: one product in one region, start and end dates, discount percent and mechanic.'
AS SELECT promo_id, sku, region, start_date, end_date, discount_pct, mechanic
FROM read_files(
  '${source_volume_path}/tables/promotions.csv',
  format => 'csv', header => true, mode => 'FAILFAST',
  schema => 'promo_id STRING, sku STRING, region STRING, start_date DATE, end_date DATE, discount_pct INT, mechanic STRING'
);

CREATE OR REFRESH MATERIALIZED VIEW bronze_distributors
COMMENT 'Bronze: distributors.csv as loaded. Six distributors, two per region.'
AS SELECT distributor_id, distributor_name, region
FROM read_files(
  '${source_volume_path}/tables/distributors.csv',
  format => 'csv', header => true, mode => 'FAILFAST',
  schema => 'distributor_id STRING, distributor_name STRING, region STRING'
);

-- Data contract (PRD FR-0c): each bronze table must hold exactly the rows of its CSV.
-- A mismatch fails the pipeline update, so CI turns red.
CREATE OR REFRESH MATERIALIZED VIEW dq_bronze_row_counts (
  CONSTRAINT row_count_matches_source EXPECT (actual_rows = expected_rows) ON VIOLATION FAIL UPDATE
)
COMMENT 'Data quality: bronze row counts against the counts stated in the brief.'
AS
SELECT 'bronze_sales' AS table_name, 165984 AS expected_rows, (SELECT count(*) FROM bronze_sales) AS actual_rows
UNION ALL SELECT 'bronze_products', 40, (SELECT count(*) FROM bronze_products)
UNION ALL SELECT 'bronze_stores', 60, (SELECT count(*) FROM bronze_stores)
UNION ALL SELECT 'bronze_promotions', 134, (SELECT count(*) FROM bronze_promotions)
UNION ALL SELECT 'bronze_distributors', 6, (SELECT count(*) FROM bronze_distributors);
