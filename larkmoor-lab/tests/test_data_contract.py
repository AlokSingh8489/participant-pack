"""Data contract for the source files in the repo's data/ folder (PRD FR-0c).

The same counts are checked again after CI uploads the files to the raw volume.
"""

import csv
from pathlib import Path

import pytest

DATA_DIR = Path(__file__).resolve().parents[2] / "data"

EXPECTED_ROWS = {
    "sales.csv": 165_984,
    "products.csv": 40,
    "stores.csv": 60,
    "promotions.csv": 134,
    "distributors.csv": 6,
}

EXPECTED_COLUMNS = {
    "sales.csv": ["week_start", "store_id", "sku", "units", "gross_revenue_usd",
                  "discount_usd", "net_revenue_usd", "promo_id"],
    "products.csv": ["sku", "product_name", "brand", "category", "pack_size",
                     "list_price_usd", "launch_date"],
    "stores.csv": ["store_id", "store_name", "retailer", "region", "city", "channel",
                   "format", "distributor_id", "opened_date"],
    "promotions.csv": ["promo_id", "sku", "region", "start_date", "end_date",
                       "discount_pct", "mechanic"],
    "distributors.csv": ["distributor_id", "distributor_name", "region"],
}


def _read(name):
    with open(DATA_DIR / "tables" / name, newline="") as f:
        rows = list(csv.reader(f))
    return rows[0], rows[1:]


@pytest.mark.parametrize("name", sorted(EXPECTED_ROWS))
def test_table_row_count(name):
    _, rows = _read(name)
    assert len(rows) == EXPECTED_ROWS[name]


@pytest.mark.parametrize("name", sorted(EXPECTED_COLUMNS))
def test_table_columns(name):
    header, _ = _read(name)
    assert header == EXPECTED_COLUMNS[name]


def test_ten_pdfs_numbered_01_to_10():
    pdfs = sorted(p.name for p in (DATA_DIR / "pdfs").glob("*.pdf"))
    assert [p[:2] for p in pdfs] == [f"{i:02d}" for i in range(1, 11)]
