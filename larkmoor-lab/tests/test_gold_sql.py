"""Tasks 2.2a and 2.2b: static checks on the gold SQL (spec: docs/gold-tables.md). The data checks run in the pipeline."""

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / "src" / "pipeline" / "gold.sql").read_text()
SQL = re.sub(r"--[^\n]*", "", RAW)
PRODUCTS = ROOT.parent / "data" / "tables" / "products.csv"

GOLD_TABLES = (
    "gold_sales_enriched",
    "gold_revenue_by_period",
    "gold_products",
    "gold_promotions_enriched",
    "gold_distributor_quarterly_volume",
)
CTES = {"parsed", "overlaps", "promo_sales", "volume"}


def column_block(table: str) -> list:
    """Lines of the declared column list of <table>, without constraints."""
    block = re.search(rf"MATERIALIZED VIEW {table} \((.*?)\n\)\nCOMMENT", SQL, re.S)
    assert block, f"no column list for {table}"
    return [line.strip() for line in block.group(1).strip().splitlines() if not line.strip().startswith("CONSTRAINT")]


def test_pipeline_includes_gold():
    assert "../src/pipeline/gold.sql" in (ROOT / "resources" / "pipeline.yml").read_text()


def test_every_gold_table_and_column_has_a_comment_for_genie():
    for table in GOLD_TABLES:
        assert re.search(rf"MATERIALIZED VIEW {table} \(.*?\n\)\nCOMMENT '", SQL, re.S), table
        for line in column_block(table):
            assert " COMMENT '" in line, f"{table}: {line}"


def test_gold_reads_only_bronze_and_gold():
    assert "read_files" not in SQL
    sources = set(re.findall(r"\b(?:FROM|JOIN)\s+(\w+)", SQL))
    assert sources <= {"bronze_sales", "bronze_products", "bronze_stores", "bronze_distributors",
                       "bronze_promotions", *CTES, *GOLD_TABLES}, sources


def test_joins_are_left_joins_with_not_null_expectations():
    assert not re.search(r"\b(?:INNER|RIGHT|FULL)\s+JOIN", SQL)
    for name in ("product_found", "store_found", "distributor_found"):
        assert f"CONSTRAINT {name} EXPECT" in SQL


def test_money_is_decimal_not_float():
    assert "DOUBLE" not in SQL and "FLOAT" not in SQL
    for line in [line for table in GOLD_TABLES for line in column_block(table)]:
        if line.split()[0].endswith("_usd"):
            assert line.split()[1].startswith("DECIMAL("), line


def test_fiscal_quarter_uses_week_start():
    assert "concat('Q', quarter(s.week_start), ' FY', year(s.week_start)) AS fiscal_quarter" in SQL


def test_pack_size_pattern_parses_every_product():
    patterns = set(re.findall(r"regexp_extract\(pack_size, '([^']+)'", SQL))
    assert len(patterns) == 1, "use one pack size pattern"
    pattern = re.compile(patterns.pop())
    with open(PRODUCTS, newline="") as f:
        sizes = [row["pack_size"] for row in csv.DictReader(f)]
    assert len(sizes) == 40
    for size in sizes:
        assert pattern.match(size), size
    assert pattern.match("12 x 355 ml").groups() == ("12", "355", "ml")
    assert pattern.match("1.5 L").groups() == (None, "1.5", "L")


def test_dq_checks_cover_row_counts_and_totals():
    for check in ("G1", "G3a", "G3b", "G3c", "G3d", "G4a", "G4b", "G4c", "G4d", "G7a", "G7b"):
        assert f"'{check}'" in SQL, check
    for rows in (84, 40, 134, 42):
        assert f"CAST({rows} AS DECIMAL(18,2))" in SQL, rows
    assert "EXPECT (actual = expected) ON VIOLATION FAIL UPDATE" in SQL


def test_promotion_overlap_rule_and_duration():
    assert "b.sku = a.sku AND b.region = a.region AND b.promo_id <> a.promo_id" in SQL
    assert "a.start_date <= b.end_date AND b.start_date <= a.end_date" in SQL
    assert "datediff(pr.end_date, pr.start_date) + 1 AS duration_days" in SQL
    assert "concat('Q', quarter(pr.start_date), ' FY', year(pr.start_date)) AS start_fiscal_quarter" in SQL


def test_distributor_volume_includes_online_and_splits_it():
    names = [line.split()[0] for line in column_block("gold_distributor_quarterly_volume")]
    for col in ("qualifying_net_revenue_usd", "retail_net_revenue_usd", "online_net_revenue_usd"):
        assert col in names
    assert "qualifying_net_revenue_usd = retail_net_revenue_usd + online_net_revenue_usd" in SQL


def test_no_policy_values_in_gold():
    """ADR-0001: limits, ceilings and rebate tiers come from the documents, never from gold."""
    names = [line.split()[0] for table in GOLD_TABLES for line in column_block(table)]
    for word in ("limit", "max", "ceiling", "tier", "rate", "breach"):
        assert not [n for n in names if word in n], word
