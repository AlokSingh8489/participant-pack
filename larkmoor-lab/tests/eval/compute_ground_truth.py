"""Task 2.0: expected answers for the brief's example questions, computed independently of Databricks.

Reads only the repo's data/tables/*.csv with the Python standard library and exact Decimal arithmetic,
and writes tests/eval/expected_answers.json. Gold tables (2.2a/b), Genie and the chatbot are checked
against this file. test_ground_truth.py fails if the JSON no longer matches this script.

Document facts below are TEST FIXTURES with their citations: they encode what the PDFs say so the
expected answers can be computed. The product itself never stores these values (ADR-0001, ADR-0004).

    python3 tests/eval/compute_ground_truth.py          # rewrite expected_answers.json
"""

import csv
import json
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "data" / "tables"
OUT = HERE / "expected_answers.json"
CENT = Decimal("0.01")

# --- Document facts (fixtures), each with its source --------------------------------------------
DOC02 = "Trade promotion policy (doc 02)"
DOC03 = "Pricing and price ladder guidelines (doc 03)"
DOC04 = "Distribution agreement: Northline Distribution (doc 04)"
DOC07 = "Product specification catalog (doc 07)"
DOC08 = "Returns and recall procedure (doc 08, scanned)"
DOC09 = "Consumer research summary 2026 (doc 09)"

MAX_DISCOUNT_PCT = {"Snacks": 25, "Beverages": 20, "Breakfast": 15, "Sauces & Spreads": 20}  # doc 02 §3.1 p.2
MAX_DURATION_DAYS = 28                                                                     # doc 02 §3.2 p.2
PRICE_CEILING_USD = {"Snacks": Decimal("5.50"), "Beverages": Decimal("6.30"),               # doc 03 §2 p.1
                     "Breakfast": Decimal("6.00"), "Sauces & Spreads": Decimal("4.50")}
REBATE_TIERS = [(Decimal("0"), Decimal("0.000")), (Decimal("1450000"), Decimal("0.015")),   # doc 04 §4.2 p.2
                (Decimal("2000000"), Decimal("0.020")), (Decimal("2950000"), Decimal("0.025"))]
PEANUT_SKUS = {"LM-SN-08": 1, "LM-SN-11": 1, "LM-BK-05": 2, "LM-SS-04": 3, "LM-SS-05": 3}  # doc 07, sku: page


# --- Helpers ------------------------------------------------------------------------------------
def read(name):
    with open(DATA / name, newline="") as f:
        return list(csv.DictReader(f))


def money(x: Decimal) -> str:
    return str(x.quantize(CENT, ROUND_HALF_UP))


def fiscal_quarter(d: date) -> str:
    """Brief §3: a week counts in the quarter and year of its week_start; FY = calendar year."""
    return f"Q{(d.month - 1) // 3 + 1} FY{d.year}"


def rebate_rate(volume: Decimal) -> Decimal:
    """Doc 04 §4.2-4.3: the rate of the tier reached applies to all qualifying volume."""
    rate = Decimal("0")
    for threshold, tier_rate in REBATE_TIERS:
        if volume >= threshold:
            rate = tier_rate
    return rate


# --- Data ---------------------------------------------------------------------------------------
products = {r["sku"]: r for r in read("products.csv")}
stores = {r["store_id"]: r for r in read("stores.csv")}
distributors = {r["distributor_id"]: r for r in read("distributors.csv")}
promotions = read("promotions.csv")
sales = read("sales.csv")
for s in sales:
    s["week"] = date.fromisoformat(s["week_start"])
    s["fq"] = fiscal_quarter(s["week"])
    s["net"] = Decimal(s["net_revenue_usd"])
    s["region"] = stores[s["store_id"]]["region"]


def net_by(rows, key):
    totals = defaultdict(Decimal)
    for s in rows:
        totals[key(s)] += s["net"]
    return totals


answers = []


def add(qid, kind, question, answer, sources, how, detail=None):
    entry = {"id": qid, "type": kind, "question": question, "answer": answer, "sources": sources, "how": how}
    if detail is not None:
        entry["detail"] = detail
    answers.append(entry)


# --- Documents only -----------------------------------------------------------------------------
add("D1", "documents", "What is the maximum discount the trade promotion policy allows on a Snacks promotion?",
    "25%", [f"{DOC02} §3.1, p. 2"], "Read from the maximum discount table")
add("D2", "documents", "What is the shelf life of Puffwick Butter Popcorn?",
    "210 days (LM-SN-06, 90 g; counted from the date of manufacture)", [f"{DOC07}, p. 1"],
    "Read from the catalog row for LM-SN-06")
add("D3", "documents", "Within how many hours must stores be told about a Class I recall?",
    "4 hours", [f"{DOC08}, p. 1"], "Read from the recall class table (OCR of the scanned page, checked in task 1.2)")
add("D4", "documents", "Which purchase driver did the most shoppers choose in the 2026 consumer research?",
    "Taste, chosen by 71% of shoppers", [f"{DOC09} §2, p. 1"], "Highest share in the purchase driver table")

# --- Tables only --------------------------------------------------------------------------------
q2_26 = [s for s in sales if s["fq"] == "Q2 FY2026"]
add("T1", "tables", "What was Larkmoor's total net revenue in Q2 FY2026?",
    {"net_revenue_usd": money(sum(s["net"] for s in q2_26))}, ["sales"],
    "Sum net_revenue_usd where week_start is in Apr-Jun 2026")

by_region_25 = net_by([s for s in sales if s["week"].year == 2025], lambda s: s["region"])
top_region = max(by_region_25, key=by_region_25.get)
add("T2", "tables", "Which region had the highest net revenue in FY2025, and how much?",
    {"region": top_region, "net_revenue_usd": money(by_region_25[top_region])}, ["sales", "stores"],
    "Sales joined to stores, week_start in 2025, net revenue grouped by region",
    {r: money(v) for r, v in sorted(by_region_25.items(), key=lambda kv: -kv[1])})

units_t3 = sum(int(s["units"]) for s in sales if s["sku"] == "LM-SN-01" and s["region"] == "West"
               and s["week"].year == 2026 and s["week"].month == 8)
add("T3", "tables", "How many units of Kettlebright Sea Salt Kettle Chips (150 g) were sold in the West region "
    "in August 2026?", {"sku": "LM-SN-01", "units": units_t3}, ["sales", "stores", "products"],
    "SKU LM-SN-01 (not the 300 g family pack LM-SN-04), West stores, week_start in August 2026")

by_sku_q1 = net_by([s for s in sales if s["fq"] == "Q1 FY2026"], lambda s: s["sku"])
top3 = sorted(by_sku_q1.items(), key=lambda kv: -kv[1])[:3]
add("T4", "tables", "Which three products had the highest net revenue in Q1 FY2026?",
    [{"rank": i + 1, "sku": k, "product_name": products[k]["product_name"], "pack_size": products[k]["pack_size"],
      "net_revenue_usd": money(v)} for i, (k, v) in enumerate(top3)],
    ["sales", "products"], "Net revenue by SKU, week_start in Jan-Mar 2026, top 3",
    {"fourth": {"sku": sorted(by_sku_q1.items(), key=lambda kv: -kv[1])[3][0],
                "net_revenue_usd": money(sorted(by_sku_q1.values(), reverse=True)[3])}})

# --- Documents and tables together --------------------------------------------------------------
for p in promotions:
    p["start"], p["end"] = date.fromisoformat(p["start_date"]), date.fromisoformat(p["end_date"])
    p["category"] = products[p["sku"]]["category"]
    p["duration_days"] = (p["end"] - p["start"]).days + 1
for p in promotions:
    p["overlaps"] = sorted(q["promo_id"] for q in promotions if q is not p and q["sku"] == p["sku"]
                           and q["region"] == p["region"] and p["start"] <= q["end"] and q["start"] <= p["end"])
breaches = []
q2_promos = [p for p in promotions if fiscal_quarter(p["start"]) == "Q2 FY2026"]
for p in q2_promos:
    rules = []
    if Decimal(p["discount_pct"]) > MAX_DISCOUNT_PCT[p["category"]]:
        rules.append(f"§3.1 maximum discount: {p['discount_pct']}% > {MAX_DISCOUNT_PCT[p['category']]}% "
                     f"for {p['category']}")
    if p["duration_days"] > MAX_DURATION_DAYS:
        rules.append(f"§3.2 maximum duration: {p['duration_days']} days > {MAX_DURATION_DAYS} days")
    if p["overlaps"]:
        rules.append(f"§3.3 one promotion at a time: overlaps {', '.join(p['overlaps'])}")
    if rules:
        breaches.append({"promo_id": p["promo_id"], "sku": p["sku"], "product_name": products[p["sku"]]["product_name"],
                         "region": p["region"], "start_date": p["start_date"], "end_date": p["end_date"],
                         "rules_broken": rules})
add("B1", "both", "Which promotions that started in Q2 FY2026 broke the trade promotion policy, and which rule did "
    "each break?", breaches, ["promotions", "products", f"{DOC02} §3.1-3.3, p. 2"],
    "Promotions with start_date in Apr-Jun 2026 checked against §3.1 (max discount by category), §3.2 (max 28 days, "
    "start to end inclusive) and §3.3 (overlap: same sku and region, overlapping dates). §3.4 (6-week request "
    "notice) cannot be checked: the data has no request dates.",
    {"promotions_checked": len(q2_promos),
     "breaches_by_rule": {"§3.1": sum(any(r.startswith("§3.1") for r in b["rules_broken"]) for b in breaches),
                          "§3.2": sum(any(r.startswith("§3.2") for r in b["rules_broken"]) for b in breaches),
                          "§3.3": sum(any(r.startswith("§3.3") for r in b["rules_broken"]) for b in breaches)}})

peanut_rev = net_by([s for s in q2_26 if s["sku"] in PEANUT_SKUS], lambda s: s["sku"])
add("B2", "both", "How much net revenue came from products containing peanuts in Q2 FY2026?",
    {"net_revenue_usd": money(sum(peanut_rev.values())), "skus": sorted(PEANUT_SKUS)},
    ["sales", f"{DOC07}, pp. 1-3 (allergen column)"],
    "Peanut products from the catalog's allergen column, then net revenue where week_start is in Apr-Jun 2026",
    {k: money(peanut_rev[k]) for k in sorted(PEANUT_SKUS)})

above = [{"sku": k, "product_name": r["product_name"], "category": r["category"], "list_price_usd": r["list_price_usd"],
          "ceiling_usd": str(PRICE_CEILING_USD[r["category"]])}
         for k, r in sorted(products.items()) if Decimal(r["list_price_usd"]) > PRICE_CEILING_USD[r["category"]]]
add("B3", "both", "Which products are listed above their category's list price ceiling?", above,
    ["products", f"{DOC03} §2, p. 1"], "list_price_usd compared with the category ceiling per pack")

northline_stores = sorted(k for k, st in stores.items() if st["distributor_id"] == "D01")
vol = sum(s["net"] for s in q2_26 if stores[s["store_id"]]["distributor_id"] == "D01")
rate = rebate_rate(vol)
online_north = sum(s["net"] for s in q2_26 if s["store_id"] == "ST-058")
add("B4", "both", "What volume rebate does Northline Distribution earn for Q2 FY2026?",
    {"qualifying_volume_usd": money(vol), "rebate_rate": f"{rate * 100:.1f}%", "rebate_usd": money(vol * rate)},
    ["sales", "stores", "distributors", f"{DOC04} §4.1-4.3, p. 2"],
    "Net revenue (after promotional discounts) of all stores whose distributor_id is D01, incl. Larkmoor Online "
    "North (ST-058), week_start in Apr-Jun 2026; the tier's rate applies to all of it",
    {"distributor": distributors["D01"]["distributor_name"], "stores": len(northline_stores),
     "includes_online_store": "ST-058" in northline_stores,
     # Common mistake: leaving out Larkmoor Online North drops the volume below the first tier.
     "volume_without_online_north_usd": money(vol - online_north),
     "rate_without_online_north": f"{rebate_rate(vol - online_north) * 100:.1f}%"})

# --- Should decline -----------------------------------------------------------------------------
add("X1", "decline", "Which competitor sells the most kettle chips in the West region?",
    "DECLINE: no competitor data in the documents or the tables", [],
    "Sales data covers only Larkmoor's own products; no document reports competitor sales")

if __name__ == "__main__":
    OUT.write_text(json.dumps(answers, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {len(answers)} expected answers to {OUT}")
