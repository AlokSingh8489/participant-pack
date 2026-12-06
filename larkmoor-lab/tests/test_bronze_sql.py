"""Task 2.1: the bronze SQL must match the CSVs, so a header change fails here before it reaches Databricks."""

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# SQL without "--" comments, so comment text never counts as code.
SQL = re.sub(r"--[^\n]*", "", (ROOT / "src" / "pipeline" / "bronze.sql").read_text())
TABLES = ROOT.parent / "data" / "tables"

EXPECTED_ROWS = {"sales": 165_984, "products": 40, "stores": 60, "promotions": 134, "distributors": 6}


def declared_schema(table: str) -> list:
    """Column names in the read_files schema for <table>.csv."""
    block = re.search(rf"tables/{table}\.csv'.*?schema => '([^']+)'", SQL, re.S)
    assert block, f"no read_files schema for {table}.csv"
    columns = re.split(r",(?![^(]*\))", block.group(1))  # ignore commas inside DECIMAL(12,2)
    return [col.strip().split()[0] for col in columns]


def test_every_csv_has_a_bronze_table():
    for table in EXPECTED_ROWS:
        assert f"MATERIALIZED VIEW bronze_{table}" in SQL


def test_declared_columns_match_csv_headers():
    for table in EXPECTED_ROWS:
        with open(TABLES / f"{table}.csv", newline="") as f:
            header = next(csv.reader(f))
        assert declared_schema(table) == header, table


def test_row_count_contract_matches_source():
    for table, rows in EXPECTED_ROWS.items():
        assert re.search(rf"'bronze_{table}'(?: AS table_name)?, {rows}\b", SQL), table


def test_money_columns_are_decimal_not_float():
    assert "DOUBLE" not in SQL and "FLOAT" not in SQL
    for col in ("gross_revenue_usd", "discount_usd", "net_revenue_usd", "list_price_usd"):
        assert re.search(rf"{col} DECIMAL\(\d+,2\)", SQL), col


def test_failfast_on_every_read():
    assert SQL.count("read_files(") == SQL.count("mode => 'FAILFAST'") == 5
