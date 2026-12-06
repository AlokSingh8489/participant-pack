# Gold table specification

| | |
|---|---|
| Status | Draft v1 (2026-12-06), written before tasks 2.2a and 2.2b are built |
| Related | [SAD section 3.1](SAD.md) (summary and lineage), [ADR-0001](adr/0001-cross-source-questions.md) (facts in gold, rules in documents), [ADR-0004](adr/0004-ontology-layer.md) (ontology), [ground truth](../tests/eval/expected_answers.json) (task 2.0) |
| Built by | Lakeflow pipeline `larkmoor-as1063`, file `src/pipeline/gold.sql`, in `ai_workshop.as1063` |

This document is the contract for the gold layer: what each table contains, how every column is derived from bronze, and how we prove it is right. Gold is what Genie, the dashboard and (through Genie) the chatbot read, so a mistake here becomes a wrong answer.

---

## 1. Principles

1. **Built only from bronze** (and other gold tables). Gold never reads the CSVs directly.
2. **Facts only, no policy values.** Gold holds things like a promotion's length in days, never the 28-day limit. Limits, ceilings and rebate tiers stay in the documents and are applied at question time ([ADR-0001](adr/0001-cross-source-questions.md)).
3. **Materialized views.** Every pipeline update recomputes each table from its inputs, the same as bronze.
4. **No silent row loss.** Joins are `LEFT JOIN` plus an expectation that the joined columns are not NULL. An `INNER JOIN` would silently drop rows with a missing key; this way, a missing key fails the update.
5. **Exact money.** All amounts stay `DECIMAL`, and are summed in `DECIMAL`, never `FLOAT`.
6. **Self-describing.** Every table and column has a `COMMENT` written for Genie: what it is, its unit, and an example value.
7. **One calendar rule everywhere**, defined in section 2.

---

## 2. Fiscal calendar rule (from the brief, section 3)

> *"Weeks start on a Monday, and a week counts in the month, quarter and year of its `week_start` date. The financial year is the calendar year."*

| Column | Formula (Spark SQL) | Example for `week_start = 2026-06-29` |
|---|---|---|
| `fiscal_year` | `year(week_start)` | `2026` |
| `fiscal_quarter_num` | `quarter(week_start)` | `2` |
| `fiscal_quarter` | `concat('Q', quarter(week_start), ' FY', year(week_start))` | `Q2 FY2026` |
| `fiscal_quarter_start` | `make_date(year(week_start), (quarter(week_start) - 1) * 3 + 1, 1)` | `2026-04-01` (sorts the quarters correctly) |
| `month_start` | `date_trunc('MONTH', week_start)::date` | `2026-06-01` |
| `month_name` | `date_format(week_start, 'MMMM yyyy')` | `June 2026` |

**The boundary trap:** 7 of the 91 weeks span two quarters. Each counts **entirely** in the quarter of its Monday:

| `week_start` | Days in the next quarter | Counts in |
|---|---|---|
| 2025-03-31 | 6 (Apr 1-6) | Q1 FY2025 |
| 2025-06-30 | 6 (Jul 1-6) | Q2 FY2025 |
| 2025-09-29 | 5 (Oct 1-5) | Q3 FY2025 |
| 2025-12-29 | 4 (Jan 1-4, 2026) | Q4 **FY2025** |
| 2026-03-30 | 5 (Apr 1-5) | Q1 FY2026 |
| 2026-06-29 | 5 (Jul 1-5) | Q2 FY2026 |
| 2026-09-28 | 4 (Oct 1-4) | Q3 FY2026 |

Day-level date filters such as `BETWEEN '2026-04-01' AND '2026-06-30'` happen to give the same answer for quarters, because every week is labelled by its Monday. But "Q2 FY2026" must always be answered with `fiscal_quarter = 'Q2 FY2026'`, so the rule lives in one place. 18 weeks span two months; the same rule applies (`month_start` comes from the Monday).

Data coverage: 91 weeks, every one a Monday, no gaps, from **2025-01-06 to 2026-09-28**. That is 7 fiscal quarters, **Q1 FY2025 to Q3 FY2026**.

---

## 3. Facts about the data that shape the logic

These were checked on 2026-12-06 against `data/tables`.

| Fact | Consequence for gold |
|---|---|
| `(store_id, sku, week_start)` is unique in sales | `gold_sales_enriched` keeps exactly one row per sales row: 165,984 |
| Sales are **sparse**: 165,984 of 60 × 40 × 91 = 218,400 possible rows | No row means no sales that week. Averages "per store per week" must state their denominator. |
| 3 products launched after the data starts: LM-BV-10 (2025-05-05), LM-BK-10 (2025-09-01), LM-SN-12 (2026-02-02) | They have no sales before launch. Year-on-year comparisons for them are partial. |
| Every sales `promo_id` matches its promotion's sku, region and dates; no sales row inside a promotion window is missing its `promo_id`; `discount_usd > 0` only on promotional rows | Promotion actuals can be summed by joining on `promo_id` alone |
| All 134 promotions start on a Monday and end on a Sunday; every promotion has sales | `duration_days` is always a multiple of 7 |
| Each store has exactly one `distributor_id`, including the 3 Larkmoor Online stores (ST-058 → D01 Northline, ST-059 → D03 Southgate, ST-060 → D05 Westrange) | Distributor volume comes from the store's distributor, so the online store is included automatically (doc 04 §4.1) |
| `net_revenue_usd = gross_revenue_usd - discount_usd` on every row (enforced in bronze) | Gold never recomputes net; it sums the stored value |
| `pack_size` has 2 shapes: `"<size> <unit>"` (e.g. `150 g`, `1.5 L`, `1 kg`) and `"<count> x <size> <unit>"` (e.g. `12 x 355 ml`, `6 x 35 g`). Units are g, kg, ml, L | Parse it into count, size and unit, plus a total in base units (g or ml) |

---

## 4. Tables

Build order (the pipeline works it out from the queries):

```mermaid
flowchart LR
  bs[bronze_sales] & bp[bronze_products] & bst[bronze_stores] & bd[bronze_distributors] --> gse[gold_sales_enriched]
  bp --> gp[gold_products]
  gse --> grp[gold_revenue_by_period]
  gse --> gdv[gold_distributor_quarterly_volume]
  bpr[bronze_promotions] & gp & gse --> gpe[gold_promotions_enriched]
  gse & grp & gdv & gp & gpe --> dq[dq_gold_checks]
```

| Table | Task | Grain | Expected rows |
|---|---|---|---|
| `gold_sales_enriched` | 2.2a | store × sku × week | 165,984 |
| `gold_revenue_by_period` | 2.2a | fiscal quarter × region × category | 84 (7 × 3 × 4) |
| `gold_products` | 2.2a | sku | 40 |
| `gold_promotions_enriched` | 2.2b | promotion | 134 |
| `gold_distributor_quarterly_volume` | 2.2b | distributor × fiscal quarter | 42 (6 × 7) |
| `dq_gold_checks` | 2.2a/b | one row per check | n/a |

---

### 4.1 `gold_sales_enriched` (task 2.2a)

**Purpose:** the main fact table. Every sales row, with the names, groupings and calendar needed to answer any sales question without further joins.

**Joins:**

| From | To | Key | Type | Expected match |
|---|---|---|---|---|
| `bronze_sales s` | `bronze_products p` | `s.sku = p.sku` | LEFT | 100% (40 SKUs) |
| `bronze_sales s` | `bronze_stores st` | `s.store_id = st.store_id` | LEFT | 100% (60 stores) |
| `bronze_stores st` | `bronze_distributors d` | `st.distributor_id = d.distributor_id` | LEFT | 100% (6 distributors) |

**Columns:**

| Column | Type | Derivation | Example |
|---|---|---|---|
| `week_start` | DATE | `s.week_start` | 2026-08-03 |
| `fiscal_year`, `fiscal_quarter_num`, `fiscal_quarter`, `fiscal_quarter_start`, `month_start`, `month_name` | | Section 2 formulas | 2026, 3, `Q3 FY2026`, 2026-07-01, 2026-08-01, `August 2026` |
| `store_id`, `store_name`, `retailer`, `city`, `format` | STRING | from `bronze_stores` | ST-041, … |
| `region` | STRING | `st.region` (North, South, West) | West |
| `channel` | STRING | `st.channel` (Retail, E-commerce) | Retail |
| `is_online_store` | BOOLEAN | `st.channel = 'E-commerce'` | false |
| `distributor_id`, `distributor_name` | STRING | from `bronze_distributors` via the store | D05, Westrange Supply |
| `sku`, `product_name`, `brand`, `category`, `pack_size` | STRING | from `bronze_products` | LM-SN-01, Kettlebright Sea Salt Kettle Chips, Kettlebright, Snacks, 150 g |
| `list_price_usd` | DECIMAL(6,2) | `p.list_price_usd` | 3.49 |
| `units` | INT | `s.units` | 132 |
| `gross_revenue_usd`, `discount_usd`, `net_revenue_usd` | DECIMAL(12,2) | from `bronze_sales` | 460.68, 0.00, 460.68 |
| `promo_id` | STRING | `s.promo_id` (NULL = no promotion) | NULL (e.g. PR-2026-022 on a promoted row) |
| `is_promo` | BOOLEAN | `s.promo_id IS NOT NULL` | false |

**SQL (draft):**
```sql
CREATE OR REFRESH MATERIALIZED VIEW gold_sales_enriched (
  CONSTRAINT product_found     EXPECT (category IS NOT NULL)        ON VIOLATION FAIL UPDATE,
  CONSTRAINT store_found       EXPECT (region IS NOT NULL)          ON VIOLATION FAIL UPDATE,
  CONSTRAINT distributor_found EXPECT (distributor_name IS NOT NULL) ON VIOLATION FAIL UPDATE
)
COMMENT '…'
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
  s.promo_id, s.promo_id IS NOT NULL AS is_promo
FROM bronze_sales s
LEFT JOIN bronze_products p ON s.sku = p.sku
LEFT JOIN bronze_stores st ON s.store_id = st.store_id
LEFT JOIN bronze_distributors d ON st.distributor_id = d.distributor_id;
```

**Answers:** T3 (units by product, region and month), T4 (top products in a quarter), B2 (revenue for the peanut SKUs from doc 07), and any ad-hoc slice.

---

### 4.2 `gold_revenue_by_period` (task 2.2a)

**Purpose:** a small summary for the dashboard and the most common questions (totals by quarter, region and category).

**Grain:** `fiscal_quarter × region × category`, 84 rows. `fiscal_year` is included so FY totals are a simple sum.

| Column | Derivation |
|---|---|
| `fiscal_year`, `fiscal_quarter_num`, `fiscal_quarter`, `fiscal_quarter_start`, `region`, `category` | group keys |
| `units` | `sum(units)` |
| `gross_revenue_usd`, `discount_usd`, `net_revenue_usd` | `sum(...)` |
| `promo_net_revenue_usd` | `sum(CASE WHEN is_promo THEN net_revenue_usd ELSE 0 END)` |
| `promo_share_of_net` | `promo_net_revenue_usd / net_revenue_usd` (DECIMAL, 4 places) |
| `sales_rows` | `count(*)`, for checks |

```sql
AS SELECT fiscal_year, fiscal_quarter_num, fiscal_quarter, fiscal_quarter_start, region, category,
  sum(units) AS units, sum(gross_revenue_usd) AS gross_revenue_usd, sum(discount_usd) AS discount_usd,
  sum(net_revenue_usd) AS net_revenue_usd,
  sum(CASE WHEN is_promo THEN net_revenue_usd ELSE 0 END) AS promo_net_revenue_usd,
  CAST(sum(CASE WHEN is_promo THEN net_revenue_usd ELSE 0 END) / sum(net_revenue_usd) AS DECIMAL(5,4)) AS promo_share_of_net,
  count(*) AS sales_rows
FROM gold_sales_enriched
GROUP BY ALL;
```

**Answers:** T1 (quarter total), T2 (region by FY), and the dashboard's revenue page.

---

### 4.3 `gold_products` (task 2.2a)

**Purpose:** the product master, with pack size made usable for comparisons (for example the price ladder in doc 03 §3, where a bigger pack must cost less per gram or per millilitre).

| Column | Derivation | `12 x 355 ml` | `1.5 L` | `150 g` |
|---|---|---|---|---|
| `sku`, `product_name`, `brand`, `category`, `pack_size`, `list_price_usd`, `launch_date` | from bronze | | | |
| `pack_count` | number before ` x `, else 1 | 12 | 1 | 1 |
| `unit_size` | number before the unit | 355 | 1.5 | 150 |
| `unit` | `g`, `kg`, `ml` or `L` | ml | L | g |
| `total_size_base` | `pack_count × unit_size`, converted to g or ml (kg × 1000, L × 1000) | 4260 | 1500 | 150 |
| `base_unit` | `g` for g/kg, `ml` for ml/L | ml | ml | g |
| `price_per_100_base_usd` | `list_price_usd / total_size_base × 100` (DECIMAL, 4 places) | | | |

Parsing uses `regexp_extract(pack_size, '^(?:(\\d+) x )?([\\d.]+) (g|kg|ml|L)$', n)`. An expectation fails the update if any `pack_size` doesn't match, so a new format can't slip through as NULL.

**Answers:** B3 (list price against the doc 03 ceiling, the value coming from the document), product questions, and price-ladder checks.

---

### 4.4 `gold_promotions_enriched` (task 2.2b)

**Purpose:** one row per promotion with every fact needed to check it against the trade promotion policy (doc 02). **No limits are stored** (ADR-0001).

| Column | Derivation | Policy rule it supports (values come from doc 02) |
|---|---|---|
| `promo_id`, `sku`, `region`, `start_date`, `end_date`, `discount_pct`, `mechanic` | from `bronze_promotions` | |
| `product_name`, `brand`, `category` | join `gold_products` on `sku` | §3.1 limit is per category |
| `duration_days` | `datediff(end_date, start_date) + 1` (both ends inclusive; always a multiple of 7 here) | §3.2 maximum duration |
| `duration_weeks` | `duration_days / 7` | §3.2 ("4 consecutive weeks") |
| `start_fiscal_year`, `start_fiscal_quarter` | section 2 formulas on `start_date` | §4 "a breach is reported in the quarter in which the promotion starts" |
| `overlaps_other_promo` | `EXISTS` another promotion with the same `sku` and `region` where `a.start_date <= b.end_date AND b.start_date <= a.end_date` | §3.3 one promotion at a time |
| `overlapping_promo_ids` | `array_join(collect_list(b.promo_id), ', ')` from that self-join | §3.3 |
| `promo_sales_rows`, `promo_units`, `promo_gross_revenue_usd`, `promo_discount_usd`, `promo_net_revenue_usd`, `promo_stores` | aggregates of `gold_sales_enriched` grouped by `promo_id` | post-promotion review (§5), dashboard |

**Overlap self-join (draft):**
```sql
LEFT JOIN bronze_promotions b
  ON  b.sku = a.sku AND b.region = a.region AND b.promo_id <> a.promo_id
  AND a.start_date <= b.end_date AND b.start_date <= a.end_date
```

**Answers:** B1. Genie filters on `start_fiscal_quarter`, then compares `discount_pct`, `duration_days` and `overlaps_other_promo` with the limits the agent retrieved from doc 02 and passed in the question.

---

### 4.5 `gold_distributor_quarterly_volume` (task 2.2b)

**Purpose:** each distributor's qualifying volume per quarter, as defined in doc 04 §4.1: *net revenue, after promotional discounts, for all stores the distributor supplies, including Larkmoor Online orders it fulfils.*

**Grain:** `distributor × fiscal quarter`, 42 rows.

| Column | Derivation |
|---|---|
| `distributor_id`, `distributor_name`, `distributor_region` | group keys / from bronze |
| `fiscal_year`, `fiscal_quarter_num`, `fiscal_quarter`, `fiscal_quarter_start` | group keys |
| `qualifying_net_revenue_usd` | `sum(net_revenue_usd)` over all the distributor's stores |
| `retail_net_revenue_usd` | the same, `WHERE NOT is_online_store` |
| `online_net_revenue_usd` | the same, `WHERE is_online_store` |
| `stores_supplied` | `count(DISTINCT store_id)` |

`retail_net_revenue_usd` and `online_net_revenue_usd` are kept as separate columns **on purpose**. Without Larkmoor Online North, Northline's Q2 FY2026 volume is $1,427,030.07, below the $1.45M first tier (**0% rebate**). With it, the volume is $2,393,649.38 (**2.0%**). The split makes that visible, so neither Genie nor a reader can miss the online store. **No tiers or rates are stored**; they come from doc 04 §4.2 at question time.

**Answers:** B4. The agent retrieves the tiers from doc 04, then asks Genie for `qualifying_net_revenue_usd` (D01, Q2 FY2026) and the rebate at the stated rate.

---

## 5. Checks

Each check is an expectation with `FAIL UPDATE` in the pipeline, or a test.

| # | Check | Where | Expected |
|---|---|---|---|
| G1 | `gold_sales_enriched` row count = `bronze_sales` row count | `dq_gold_checks` | 165,984 = 165,984 |
| G2 | No NULL category, region or distributor in `gold_sales_enriched` | column expectations | 0 failures |
| G3 | Total net revenue unchanged: bronze = enriched = sum of `gold_revenue_by_period` = sum of `gold_distributor_quarterly_volume` | `dq_gold_checks` | all equal ($40,868,028.17 in FY2025; all quarters equal across tables) |
| G4 | Row counts: revenue_by_period 84, products 40, promotions 134, distributor volume 42 | `dq_gold_checks` | as listed |
| G5 | Every `pack_size` parses | `gold_products` expectation | 40 of 40 |
| G6 | `duration_days >= 1` and promotion facts are present (`category` not NULL) | `gold_promotions_enriched` expectations | 134 of 134 |
| G7 | Promotion actuals add up: `sum(promo_net_revenue_usd)` = enriched net where `is_promo` | `dq_gold_checks` | equal |
| G8 | Ground-truth answers from task 2.0 | post-deploy check with my login | see section 6 |

---

## 6. Ground-truth matching (from [`expected_answers.json`](../tests/eval/expected_answers.json))

After the merge's CI run, these queries must return exactly the task 2.0 values:

| ID | Query on gold | Expected |
|---|---|---|
| T1 | `SUM(net_revenue_usd) FROM gold_revenue_by_period WHERE fiscal_quarter = 'Q2 FY2026'` | 11,562,551.25 |
| T2 | `region, SUM(net_revenue_usd) FROM gold_revenue_by_period WHERE fiscal_year = 2025 GROUP BY region`, top 1 | South, 15,697,931.17 |
| T3 | `SUM(units) FROM gold_sales_enriched WHERE sku = 'LM-SN-01' AND region = 'West' AND month_start = '2026-08-01'` | 11,681 |
| T4 | top 3 `sku` by `SUM(net_revenue_usd)` in `gold_sales_enriched` for `Q1 FY2026` | LM-SN-04 499,161.37 · LM-BV-09 404,657.99 · LM-BV-03 393,109.84 |
| B1 (data side) | `gold_promotions_enriched WHERE start_fiscal_quarter = 'Q2 FY2026'`: 20 rows; PR-2026-022 `discount_pct` 25 (Beverages); PR-2026-028 `duration_days` 42; none overlapping | as stated |
| B2 (data side) | `SUM(net_revenue_usd) FROM gold_sales_enriched WHERE fiscal_quarter = 'Q2 FY2026' AND sku IN (LM-SN-08, LM-SN-11, LM-BK-05, LM-SS-04, LM-SS-05)` | 1,207,292.82 |
| B3 (data side) | `gold_products` prices for LM-BK-10 6.29, LM-BV-09 6.49, LM-SN-04 5.99, LM-SS-08 4.79 | as stated |
| B4 (data side) | `gold_distributor_quarterly_volume WHERE distributor_id = 'D01' AND fiscal_quarter = 'Q2 FY2026'` | qualifying 2,393,649.38; online 966,619.31; retail 1,427,030.07 |

These comparisons become an automated post-deploy check in task 3.6 (smoke test). Until then I run them after each merge.

---

## 7. Deliberately not in gold

| Not stored | Why | Where it comes from instead |
|---|---|---|
| Policy values: max discount, max duration, price ceilings, rebate tiers | ADR-0001 / ADR-0004: always cited from the source | Docs 02, 03, 04 via AI Search; pointers in `ont_rule_references` |
| Allergens, shelf life, storage | Only in doc 07, not in the data | AI Search (doc 07); entity tags on chunks (task 2.4) |
| A month-level summary table | Monthly questions are rare and `gold_sales_enriched` answers them quickly at this size | `gold_sales_enriched.month_start` |
| Ontology tables and the metric view | Built in task 2.2c on top of these tables | [SAD section 3.1a](SAD.md), [ADR-0004](adr/0004-ontology-layer.md) |
