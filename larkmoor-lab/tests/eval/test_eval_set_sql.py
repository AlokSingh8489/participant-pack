"""Task 3.1: every numeric answer in eval_set.json, computed a second way: SQL over the CSVs (SQLite, in memory).

compute_eval_set.py works in Python with Decimal. This test loads the same CSVs into SQLite and answers each
question with its own SQL, written separately, with the fiscal quarter derived in SQL from week_start. A mistake in
either (a wrong join, quarter, filter or tier) shows up as a disagreement. Floats in SQLite, so money is compared
within a cent. It does not replace a check against the deployed gold tables (that needs workspace access).
"""

import csv
import json
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "data" / "tables"
BY_ID = {e["id"]: e for e in json.loads((HERE / "eval_set.json").read_text())}

QUARTER = ("'Q' || ((CAST(substr(week_start, 6, 2) AS INTEGER) + 2) / 3) || ' FY' || substr(week_start, 1, 4)")
START_QUARTER = QUARTER.replace("week_start", "start_date")
TIER_RATE = "CASE WHEN v >= 2950000 THEN 0.025 WHEN v >= 2000000 THEN 0.02 WHEN v >= 1450000 THEN 0.015 ELSE 0 END"
LIMITS = "SELECT 'Snacks' c, 25 m UNION ALL SELECT 'Beverages', 20 UNION ALL SELECT 'Breakfast', 15 " \
         "UNION ALL SELECT 'Sauces & Spreads', 20"
MILK = "('LM-SN-03','LM-SN-05','LM-SN-06','LM-SN-07','LM-SN-12','LM-BV-09','LM-BK-08','LM-BK-09','LM-SS-08')"
NOT_RECYCLABLE = "('LM-SN-05','LM-SN-06','LM-SN-07','LM-SN-08','LM-SN-10','LM-SN-12','LM-BK-05','LM-BK-06','LM-BK-09')"


@pytest.fixture(scope="module")
def db():
    con = sqlite3.connect(":memory:")
    for name in ("sales", "stores", "products", "promotions", "distributors"):
        with open(DATA / f"{name}.csv", newline="") as f:
            rows = list(csv.reader(f))
        con.execute(f"CREATE TABLE {name} ({', '.join(rows[0])})")
        con.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(rows[0]))})", rows[1:])
    con.execute(f"CREATE VIEW s AS SELECT sales.*, {QUARTER} AS fq, CAST(substr(week_start, 1, 4) AS INTEGER) AS fy, "
                "CAST(net_revenue_usd AS REAL) AS net, CAST(units AS INTEGER) AS u, stores.region, stores.retailer, "
                "stores.channel, stores.distributor_id, products.category "
                "FROM sales JOIN stores USING (store_id) JOIN products USING (sku)")
    con.execute(f"CREATE VIEW p AS SELECT promotions.*, {START_QUARTER} AS sq, products.category, "
                "CAST(julianday(end_date) - julianday(start_date) + 1 AS INTEGER) AS days, "
                "CAST(discount_pct AS REAL) AS pct FROM promotions JOIN products USING (sku)")
    yield con
    con.close()


def one(db, sql):
    return db.execute(sql).fetchone()


def money_eq(sql_value, stored):
    return abs(Decimal(str(sql_value)) - Decimal(str(stored))) <= Decimal("0.01")


def answer(qid):
    return BY_ID[qid]["answer"]


# --- tables ---------------------------------------------------------------------------------------------------
def test_quarter_totals(db):
    net, units = one(db, "SELECT sum(net), sum(u) FROM s WHERE fq = 'Q3 FY2026'")
    assert money_eq(net, answer("ET1")["net_revenue_usd"]) and units == answer("ET2")["units"]


def test_top_retailer_category_and_distributor(db):
    retailer, net = one(db, "SELECT retailer, sum(net) n FROM s WHERE fy = 2025 GROUP BY 1 ORDER BY 2 DESC")
    assert retailer == answer("ET3")["retailer"] and money_eq(net, answer("ET3")["net_revenue_usd"])
    category, net = one(db, "SELECT category, sum(net) FROM s WHERE fq = 'Q1 FY2026' GROUP BY 1 ORDER BY 2 DESC")
    assert category == answer("ET6")["category"] and money_eq(net, answer("ET6")["net_revenue_usd"])
    dist, net = one(db, "SELECT distributor_id, sum(net) FROM s WHERE fq = 'Q3 FY2026' GROUP BY 1 ORDER BY 2 DESC")
    assert dist == answer("ET8")["distributor_id"] and money_eq(net, answer("ET8")["net_revenue_usd"])


def test_online_promotions_and_discounts(db):
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fq = 'Q2 FY2026' AND channel = 'E-commerce'")[0],
                    answer("ET4")["net_revenue_usd"])
    assert one(db, "SELECT count(*) FROM p WHERE sq = 'Q3 FY2026'")[0] == answer("ET5")["promotions"]
    assert money_eq(one(db, "SELECT sum(CAST(discount_usd AS REAL)) FROM s WHERE fy = 2025")[0],
                    answer("ET7")["discount_usd"])


# --- both -----------------------------------------------------------------------------------------------------
def breaches(db, where, rules="d.pct > l.m OR d.days > 28 OR EXISTS (SELECT 1 FROM p o WHERE o.promo_id <> d.promo_id "
             "AND o.sku = d.sku AND o.region = d.region AND o.start_date <= d.end_date AND d.start_date <= o.end_date)"):
    rows = db.execute(f"SELECT d.promo_id FROM p d JOIN ({LIMITS}) l ON l.c = d.category WHERE ({where}) AND ({rules}) "
                      "ORDER BY 1").fetchall()
    return [r[0] for r in rows]


def test_policy_breaches(db):
    assert breaches(db, "d.sq = 'Q3 FY2026'") == [b["promo_id"] for b in answer("EB1")]
    assert breaches(db, "d.sq = 'Q1 FY2026'") == []                                                      # EB2
    assert breaches(db, "substr(d.start_date, 1, 4) = '2025'", rules="d.pct > l.m") == [b["promo_id"] for b in answer("EB7")]


@pytest.mark.parametrize("qid, quarter", [("EB3", "Q1 FY2025"), ("EA1", "Q3 FY2026")])
def test_northline_rebates(db, qid, quarter):
    volume, rate = one(db, f"SELECT v, {TIER_RATE} FROM (SELECT sum(net) v FROM s "
                           f"WHERE distributor_id = 'D01' AND fq = '{quarter}')")
    assert money_eq(volume, answer(qid)["qualifying_volume_usd"])
    assert f"{rate * 100:.1f}%" == answer(qid)["rebate_rate"]
    assert money_eq(round(volume * rate, 2), answer(qid)["rebate_usd"])


def test_allergen_packaging_and_targets(db):
    assert money_eq(one(db, f"SELECT sum(net) FROM s WHERE fq = 'Q2 FY2026' AND sku IN {MILK}")[0],
                    answer("EB4")["net_revenue_usd"])
    west = one(db, "SELECT sum(net) FROM s WHERE fy = 2026 AND region = 'West' AND category = 'Snacks'")[0]
    assert money_eq(west, answer("EB5")["net_revenue_usd"])
    assert f"{west / 4320000 * 100:.1f}%" == answer("EB5")["share_of_target"]
    assert money_eq(one(db, f"SELECT sum(net) FROM s WHERE fq = 'Q3 FY2026' AND sku IN {NOT_RECYCLABLE}")[0],
                    answer("EB6")["net_revenue_usd"])
    bev = one(db, "SELECT sum(net) FROM s WHERE fy = 2025 AND category = 'Beverages'")[0]
    assert money_eq(round(bev * 1.06, 2), answer("EB8")["fy2026_needed_usd"])


# --- aliases --------------------------------------------------------------------------------------------------
def test_alias_variants(db):
    packs = dict(db.execute("SELECT sku, sum(u) FROM s WHERE region = 'West' AND week_start LIKE '2026-08-%' "
                            "AND sku IN ('LM-SN-01', 'LM-SN-04') GROUP BY 1").fetchall())
    assert packs == {"LM-SN-01": answer("EA2")["LM-SN-01 (150 g)"], "LM-SN-04": answer("EA2")["LM-SN-04 (300 g family pack)"]}
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fq = 'Q3 FY2026' AND region = 'South'")[0],
                    answer("EA3")["net_revenue_usd"])
    assert one(db, "SELECT sum(u) FROM s WHERE fq = 'Q3 FY2026' AND sku = 'LM-SN-12'")[0] == answer("EA4")["units"]
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fq = 'Q2 FY2026' AND store_id = 'ST-060'")[0],
                    answer("EA5")["net_revenue_usd"])
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fy = 2025 AND distributor_id = 'D02'")[0],
                    answer("EA6")["net_revenue_usd"])
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fq = 'Q1 FY2026' AND sku = 'LM-BV-09'")[0],
                    answer("EA7")["net_revenue_usd"])
    butter = dict(db.execute("SELECT sku, sum(u) FROM s WHERE fq = 'Q2 FY2026' AND sku IN ('LM-SS-04', 'LM-SS-05') "
                             "GROUP BY 1").fetchall())
    assert butter == {"LM-SS-04": answer("EA8")["LM-SS-04 (Creamy)"], "LM-SS-05": answer("EA8")["LM-SS-05 (Crunchy)"]}


def test_southgate_volume_shown_with_a_declined_rebate(db):
    assert money_eq(one(db, "SELECT sum(net) FROM s WHERE fq = 'Q2 FY2026' AND distributor_id = 'D03'")[0],
                    BY_ID["EX5"]["detail"]["southgate_volume_usd_if_shown"])
