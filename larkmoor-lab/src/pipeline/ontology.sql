-- Task 2.2c: ontology tables (ADR-0004, SAD section 3.1a).
-- Facts come from the data: product, store, distributor, promotion, brand, category, retailer, region, channel,
-- format, mechanic and fiscal period entities are generated here from bronze and gold, so they cannot drift.
-- Vocabulary comes from ontology/larkmoor.yaml via the ont_yaml_* tables (src/pipeline/ontology_yaml.py).
-- No rule values anywhere: ont_rule_references holds pointers to document pages only.

CREATE OR REFRESH MATERIALIZED VIEW ont_entities (
  entity_type STRING COMMENT 'Product, Store, Distributor, Promotion, Brand, Category, Retailer, Region, Channel, Format, Mechanic, FiscalQuarter, FiscalYear, Document, PolicyRule or Metric.',
  entity_id STRING COMMENT 'Id of the entity: the code for products (LM-SN-01), stores (ST-058), distributors (D01), promotions, documents (DOC-02), rules and metrics; the value itself for the others (Snacks, North, Q2 FY2026, FY2025).',
  name STRING COMMENT 'Canonical name, e.g. Kettlebright Sea Salt Kettle Chips (150 g).',
  description STRING COMMENT 'Short description with the key facts about the entity.',
  gold_table STRING COMMENT 'Gold table to filter for this entity; NULL for documents, rules and metrics.',
  gold_column STRING COMMENT 'Column to filter on, e.g. sku.',
  gold_value STRING COMMENT 'Value to filter with, e.g. LM-SN-01.',
  source STRING COMMENT 'data (generated from the tables) or yaml (from larkmoor.yaml).',
  CONSTRAINT entity_named EXPECT (entity_id IS NOT NULL AND name IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT 'Ontology: every business entity Larkmoor talks about, with the gold column and value to filter on. Products, stores, distributors, promotions and other data values are generated from the tables; documents, rules and metrics come from larkmoor.yaml.'
AS
SELECT 'Product' AS entity_type, sku AS entity_id, concat(product_name, ' (', pack_size, ')') AS name,
  concat(brand, ', ', category, ', ', pack_size, ', list price USD ', list_price_usd, ', launched ', launch_date) AS description,
  'gold_sales_enriched' AS gold_table, 'sku' AS gold_column, sku AS gold_value, 'data' AS source
FROM bronze_products
UNION ALL
SELECT 'Store', store_id, store_name,
  concat(retailer, ', ', format, ', ', city, ', ', region, ' region, ', channel, ', supplied by ', distributor_id),
  'gold_sales_enriched', 'store_id', store_id, 'data'
FROM bronze_stores
UNION ALL
SELECT 'Distributor', distributor_id, distributor_name, concat('Distributor based in the ', region, ' region'),
  'gold_sales_enriched', 'distributor_id', distributor_id, 'data'
FROM bronze_distributors
UNION ALL
SELECT 'Promotion', promo_id, concat(promo_id, ': ', sku, ' in ', region, ', ', start_date, ' to ', end_date),
  concat(mechanic, ', ', discount_pct, ' percent off, ', category, ', starts in ', start_fiscal_quarter),
  'gold_promotions_enriched', 'promo_id', promo_id, 'data'
FROM gold_promotions_enriched
UNION ALL
SELECT 'Brand', brand, brand, concat('Brand in ', max(category)), 'gold_sales_enriched', 'brand', brand, 'data'
FROM bronze_products GROUP BY brand
UNION ALL
SELECT DISTINCT 'Category', category, category, 'Product category', 'gold_sales_enriched', 'category', category, 'data'
FROM bronze_products
UNION ALL
SELECT DISTINCT 'Retailer', retailer, retailer, 'Retail chain (Larkmoor Online is Larkmoor''s own online shop)',
  'gold_sales_enriched', 'retailer', retailer, 'data'
FROM bronze_stores
UNION ALL
SELECT DISTINCT 'Region', region, region, 'Sales region', 'gold_sales_enriched', 'region', region, 'data'
FROM bronze_stores
UNION ALL
SELECT DISTINCT 'Channel', channel, channel, 'Sales channel', 'gold_sales_enriched', 'channel', channel, 'data'
FROM bronze_stores
UNION ALL
SELECT DISTINCT 'Format', format, format, 'Store format', 'gold_sales_enriched', 'format', format, 'data'
FROM bronze_stores
UNION ALL
SELECT DISTINCT 'Mechanic', mechanic, mechanic, 'Promotion mechanic', 'gold_promotions_enriched', 'mechanic', mechanic, 'data'
FROM bronze_promotions
UNION ALL
SELECT DISTINCT 'FiscalQuarter', fiscal_quarter, fiscal_quarter,
  concat('Weeks whose Monday falls in ', date_format(fiscal_quarter_start, 'MMMM yyyy'), ' to ',
         date_format(add_months(fiscal_quarter_start, 2), 'MMMM yyyy')),
  'gold_revenue_by_period', 'fiscal_quarter', fiscal_quarter, 'data'
FROM gold_revenue_by_period
UNION ALL
SELECT DISTINCT 'FiscalYear', concat('FY', fiscal_year), concat('FY', fiscal_year),
  concat('Financial year = calendar year ', fiscal_year),
  'gold_revenue_by_period', 'fiscal_year', CAST(fiscal_year AS STRING), 'data'
FROM gold_revenue_by_period
UNION ALL
SELECT entity_type, entity_id, name, description, NULL, NULL, NULL, 'yaml'
FROM ont_yaml_entities;

-- Aliases: names and codes from the data, extra quarter and year spellings, plus the curated ones in the YAML.
-- alias_norm is lower case with single spaces; look up user words by alias_norm.
-- A term that names several entities (e.g. a store name used by two stores, or "sea salt chips") is kept with
-- is_ambiguous = true. Any other ambiguity fails the update: a curated alias must never point two ways by accident.
CREATE OR REFRESH MATERIALIZED VIEW ont_synonyms (
  alias STRING COMMENT 'Word or phrase people use, e.g. Northline or sea salt chips 150g.',
  alias_norm STRING COMMENT 'alias in lower case with single spaces. Match user words against this.',
  entity_type STRING COMMENT 'Type of the entity the alias refers to.',
  entity_id STRING COMMENT 'Entity the alias refers to (see ont_entities).',
  entity_name STRING COMMENT 'Canonical name of that entity.',
  entity_count BIGINT COMMENT 'Number of entities this alias refers to. Above 1 means ambiguous.',
  is_ambiguous BOOLEAN COMMENT 'True when the alias refers to more than one entity: answer for each, labelled, or ask which.',
  sources STRING COMMENT 'Where the alias comes from: auto (data), yaml_alias, yaml_ambiguous, yaml_metric.',
  note STRING COMMENT 'Guidance for ambiguous terms.',
  CONSTRAINT alias_target_exists EXPECT (entity_name IS NOT NULL) ON VIOLATION FAIL UPDATE,
  CONSTRAINT no_accidental_ambiguity EXPECT (entity_count = 1 OR sources LIKE '%yaml_ambiguous%' OR entity_type = 'Store') ON VIOLATION FAIL UPDATE
)
COMMENT 'Ontology: aliases and synonyms -> entity. Resolve names people use (Northline, online shop North, sea salt chips, Q2 2026, revenue) to the entity id and gold filter in ont_entities.'
AS WITH candidates AS (
  SELECT product_name AS alias, 'Product' AS entity_type, sku AS entity_id, 'auto' AS source, '' AS note FROM bronze_products
  UNION ALL SELECT concat(product_name, ' ', pack_size), 'Product', sku, 'auto', '' FROM bronze_products
  UNION ALL SELECT sku, 'Product', sku, 'auto', '' FROM bronze_products
  UNION ALL SELECT store_name, 'Store', store_id, 'auto', '' FROM bronze_stores
  UNION ALL SELECT store_id, 'Store', store_id, 'auto', '' FROM bronze_stores
  UNION ALL SELECT distributor_name, 'Distributor', distributor_id, 'auto', '' FROM bronze_distributors
  UNION ALL SELECT distributor_id, 'Distributor', distributor_id, 'auto', '' FROM bronze_distributors
  UNION ALL SELECT promo_id, 'Promotion', promo_id, 'auto', '' FROM bronze_promotions
  UNION ALL SELECT name, entity_type, entity_id, 'auto', '' FROM ont_entities
    WHERE entity_type IN ('Brand', 'Category', 'Retailer', 'Region', 'Channel', 'Format', 'Mechanic', 'FiscalQuarter', 'FiscalYear')
  UNION ALL SELECT concat('Q', substr(entity_id, 2, 1), ' ', right(entity_id, 4)), entity_type, entity_id, 'auto', ''
    FROM ont_entities WHERE entity_type = 'FiscalQuarter'
  UNION ALL SELECT concat(right(entity_id, 4), ' Q', substr(entity_id, 2, 1)), entity_type, entity_id, 'auto', ''
    FROM ont_entities WHERE entity_type = 'FiscalQuarter'
  UNION ALL SELECT concat('Q', substr(entity_id, 2, 1), ' FY', right(entity_id, 2)), entity_type, entity_id, 'auto', ''
    FROM ont_entities WHERE entity_type = 'FiscalQuarter'
  UNION ALL SELECT right(entity_id, 4), entity_type, entity_id, 'auto', '' FROM ont_entities WHERE entity_type = 'FiscalYear'
  UNION ALL SELECT concat('FY', right(entity_id, 2)), entity_type, entity_id, 'auto', '' FROM ont_entities WHERE entity_type = 'FiscalYear'
  UNION ALL SELECT alias, entity_type, entity_id, source, note FROM ont_yaml_synonyms
),
grouped AS (
  SELECT lower(trim(regexp_replace(alias, '[ ]+', ' '))) AS alias_norm, entity_type, entity_id,
    first(alias) AS alias,
    array_join(array_sort(collect_set(source)), ', ') AS sources,
    max(note) AS note
  FROM candidates
  GROUP BY 1, 2, 3
)
SELECT g.alias, g.alias_norm, g.entity_type, g.entity_id, e.name AS entity_name,
  count(*) OVER (PARTITION BY g.alias_norm) AS entity_count,
  count(*) OVER (PARTITION BY g.alias_norm) > 1 AS is_ambiguous,
  g.sources, NULLIF(g.note, '') AS note
FROM grouped g
LEFT JOIN ont_entities e ON g.entity_type = e.entity_type AND g.entity_id = e.entity_id;

CREATE OR REFRESH MATERIALIZED VIEW ont_relationships (
  subject_type STRING COMMENT 'Entity type of the subject, e.g. Product.',
  subject_id STRING COMMENT 'Entity id of the subject, e.g. LM-SN-01.',
  predicate STRING COMMENT 'Relationship: has_brand, in_category, in_region, in_channel, has_format, belongs_to_retailer, supplied_by, based_in, promotes, runs_in, uses_mechanic, starts_in, in_year, defined_in, applies_to.',
  object_type STRING COMMENT 'Entity type of the object, e.g. Category.',
  object_id STRING COMMENT 'Entity id of the object, e.g. Snacks. ALL means every entity of object_type.',
  source STRING COMMENT 'data or yaml.',
  subject_found BOOLEAN COMMENT 'Check column: the subject is in ont_entities.',
  object_found BOOLEAN COMMENT 'Check column: the object is in ont_entities.',
  CONSTRAINT subject_exists EXPECT (subject_found) ON VIOLATION FAIL UPDATE,
  CONSTRAINT object_exists EXPECT (object_found OR object_id = 'ALL') ON VIOLATION FAIL UPDATE
)
COMMENT 'Ontology: how entities relate, e.g. LM-SN-01 in_category Snacks, ST-058 supplied_by D01, RULE-REBATE-TIERS applies_to D01 and is defined_in DOC-04.'
AS WITH rel AS (
  SELECT 'Product' AS subject_type, sku AS subject_id, 'has_brand' AS predicate, 'Brand' AS object_type, brand AS object_id, 'data' AS source FROM bronze_products
  UNION ALL SELECT 'Product', sku, 'in_category', 'Category', category, 'data' FROM bronze_products
  UNION ALL SELECT DISTINCT 'Brand', brand, 'in_category', 'Category', category, 'data' FROM bronze_products
  UNION ALL SELECT 'Store', store_id, 'in_region', 'Region', region, 'data' FROM bronze_stores
  UNION ALL SELECT 'Store', store_id, 'in_channel', 'Channel', channel, 'data' FROM bronze_stores
  UNION ALL SELECT 'Store', store_id, 'has_format', 'Format', format, 'data' FROM bronze_stores
  UNION ALL SELECT 'Store', store_id, 'belongs_to_retailer', 'Retailer', retailer, 'data' FROM bronze_stores
  UNION ALL SELECT 'Store', store_id, 'supplied_by', 'Distributor', distributor_id, 'data' FROM bronze_stores
  UNION ALL SELECT 'Distributor', distributor_id, 'based_in', 'Region', region, 'data' FROM bronze_distributors
  UNION ALL SELECT 'Promotion', promo_id, 'promotes', 'Product', sku, 'data' FROM gold_promotions_enriched
  UNION ALL SELECT 'Promotion', promo_id, 'runs_in', 'Region', region, 'data' FROM gold_promotions_enriched
  UNION ALL SELECT 'Promotion', promo_id, 'uses_mechanic', 'Mechanic', mechanic, 'data' FROM gold_promotions_enriched
  UNION ALL SELECT 'Promotion', promo_id, 'starts_in', 'FiscalQuarter', start_fiscal_quarter, 'data' FROM gold_promotions_enriched
  UNION ALL SELECT DISTINCT 'FiscalQuarter', fiscal_quarter, 'in_year', 'FiscalYear', concat('FY', fiscal_year), 'data' FROM gold_revenue_by_period
  UNION ALL SELECT subject_type, subject_id, predicate, object_type, object_id, 'yaml' FROM ont_yaml_relationships
)
SELECT r.subject_type, r.subject_id, r.predicate, r.object_type, r.object_id, r.source,
  s.entity_id IS NOT NULL AS subject_found,
  o.entity_id IS NOT NULL AS object_found
FROM rel r
LEFT JOIN ont_entities s ON r.subject_type = s.entity_type AND r.subject_id = s.entity_id
LEFT JOIN ont_entities o ON r.object_type = o.entity_type AND r.object_id = o.entity_id;

-- Ontology checks (ADR-0004 consequences, plan task 2.2c). A mismatch fails the update, so CI turns red.
CREATE OR REFRESH MATERIALIZED VIEW dq_ontology_checks (
  CONSTRAINT check_passes EXPECT (actual = expected) ON VIOLATION FAIL UPDATE
)
COMMENT 'Data quality: every product, store, distributor and promotion has an entity; entity keys are unique; rule pointers name a real document page.'
AS
SELECT 'O1' AS check_id, 'every product has an entity' AS description,
  (SELECT count(*) FROM bronze_products) AS expected,
  (SELECT count(*) FROM ont_entities WHERE entity_type = 'Product' AND entity_id IN (SELECT sku FROM bronze_products)) AS actual
UNION ALL SELECT 'O2', 'every store has an entity',
  (SELECT count(*) FROM bronze_stores),
  (SELECT count(*) FROM ont_entities WHERE entity_type = 'Store' AND entity_id IN (SELECT store_id FROM bronze_stores))
UNION ALL SELECT 'O3', 'every distributor has an entity',
  (SELECT count(*) FROM bronze_distributors),
  (SELECT count(*) FROM ont_entities WHERE entity_type = 'Distributor' AND entity_id IN (SELECT distributor_id FROM bronze_distributors))
UNION ALL SELECT 'O4', 'every promotion has an entity',
  (SELECT count(*) FROM bronze_promotions),
  (SELECT count(*) FROM ont_entities WHERE entity_type = 'Promotion' AND entity_id IN (SELECT promo_id FROM bronze_promotions))
UNION ALL SELECT 'O5', 'entity type + id is unique',
  (SELECT count(*) FROM ont_entities),
  (SELECT count(DISTINCT entity_type, entity_id) FROM ont_entities)
UNION ALL SELECT 'O6', 'rule pointers with an unknown document or a page beyond the document (expected 0)',
  CAST(0 AS BIGINT),
  (SELECT count(*) FROM ont_rule_references
   WHERE document_pages IS NULL
      OR CAST(element_at(split(page, '-'), -1) AS INT) > document_pages
      OR CAST(element_at(split(page, '-'), 1) AS INT) < 1)
UNION ALL SELECT 'O7', 'fiscal quarter entities (Q1 FY2025 to Q3 FY2026)',
  CAST(7 AS BIGINT),
  (SELECT count(*) FROM ont_entities WHERE entity_type = 'FiscalQuarter');
