"""Task 3.1: the extended evaluation set, computed independently of Databricks.

About 40 questions the reviewers have not shown us: documents, tables, both, declines, and alias or paraphrase
variants that exercise the ontology. Numbers are computed from the repo's data/tables/*.csv with exact Decimal
arithmetic (the helpers and data of compute_ground_truth.py, task 2.0). Document answers come from the PDF text:
each document question carries the exact `quote` it is answered from, and test_eval_set.py checks the quote is in
the PDF (data/pdfs, text extracted with pdftotext; doc 08 is a scan and was read from the page image).

Each entry:
- id, type (documents | tables | both | decline), question, answer, sources, how (as in expected_answers.json)
- facts: what a correct reply must contain. Each item is a string, or a list of alternatives (any one is enough).
  Numbers match within a cent, other text case-insensitively (scripts/check_chat.py).
- docs: documents the reply must cite (DOC-xx). tables: the gold table that holds the answer (docs/gold-tables.md);
  a hint for reading traces, not graded (Genie may use another gold table or the metric view).
- tests: what the question exercises (e.g. "alias", "ambiguous term", "relative period", "not over-declining").
- variant_of: the brief's example it varies (D1..X1), if any.

    python3 tests/eval/compute_eval_set.py          # rewrite eval_set.json
"""

import json
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import compute_ground_truth as gt
from compute_ground_truth import money, rebate_rate

HERE = Path(__file__).resolve().parent
OUT = HERE / "eval_set.json"

products, stores, distributors, promotions, sales = gt.products, gt.stores, gt.distributors, gt.promotions, gt.sales
DOC01 = "Company overview and FY2026 strategy (doc 01)"
DOC05 = "Quarterly business review: Q3 FY2026 (doc 05)"
DOC06 = "Snacks category plan 2026 (doc 06)"
DOC10 = "Packaging and sustainability commitments (doc 10)"

# --- Document facts used in calculations (test fixtures, as in compute_ground_truth.py) ------------------------
MILK_SKUS = {"LM-SN-03": 1, "LM-SN-05": 1, "LM-SN-06": 1, "LM-SN-07": 1, "LM-SN-12": 1,      # doc 07, sku: page
             "LM-BV-09": 2, "LM-BK-08": 3, "LM-BK-09": 3, "LM-SS-08": 3}
NOT_RECYCLABLE_SKUS = ["LM-SN-05", "LM-SN-06", "LM-SN-07", "LM-SN-08", "LM-SN-10", "LM-SN-12",  # doc 10 §2, p. 2
                       "LM-BK-05", "LM-BK-06", "LM-BK-09"]
SNACKS_TARGET_WEST = Decimal("4320000")                                                       # doc 06 §2, p. 1
GROWTH_TARGET = {"Beverages": Decimal("0.06")}                                                # doc 01 §4, p. 2
LATEST_QUARTER = "Q3 FY2026"  # last full quarter of data (ontology fiscal.latest_quarter): "last quarter"

entries = []


def add(qid, kind, question, answer, facts, sources, how, docs=(), tables=(), tests=(), variant_of=None,
        quote=None, detail=None):
    entry = {"id": qid, "type": kind, "question": question, "answer": answer, "facts": facts, "sources": sources,
             "docs": list(docs), "tables": list(tables), "how": how, "tests": list(tests)}
    if variant_of:
        entry["variant_of"] = variant_of
    if quote:
        entry["quote"] = quote
    if detail is not None:
        entry["detail"] = detail
    entries.append(entry)


def in_quarter(q):
    return [s for s in sales if s["fq"] == q]


def total(rows):
    return sum((s["net"] for s in rows), Decimal("0"))


def units(rows):
    return sum(int(s["units"]) for s in rows)


def pct(x: Decimal) -> str:
    return str((x * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)) + "%"


# --- Documents only (9) ---------------------------------------------------------------------------------------
add("ED1", "documents", "How long can a trade promotion run at most?",
    "4 consecutive weeks (28 days)", [["28 days", "4 weeks", "four weeks", "4 consecutive weeks"]],
    [f"{gt.DOC02} §3.2, p. 2"], "Read from §3.2 Maximum duration", docs=["DOC-02"], variant_of="D1",
    quote="A promotion may run for at most 4 consecutive weeks (28 days).")
add("ED2", "documents", "Within how many days must Northline pay a Larkmoor invoice, and what happens if it pays late?",
    "45 days from the invoice date; late payments carry interest at 1% per month", ["45 days", "1%"],
    [f"{gt.DOC04} §3.1-3.2, p. 1"], "Read from §3 Payment", docs=["DOC-04"], tests=["alias"],
    quote="The Distributor pays each Larkmoor invoice within 45 days of the invoice date.")
add("ED3", "documents", "How much notice must retail partners get before a list price increase?",
    "At least 60 days written notice (decreases need 14 days)", ["60 days"],
    [f"{gt.DOC03} §4, p. 1"], "Read from §4 Changing a list price", docs=["DOC-03"],
    quote="Retail partners must receive written notice at least 60 days before a list price increase takes effect.")
add("ED4", "documents", "What credit does a store get for damage found on arrival, and how soon must it be reported?",
    "100% of the invoice value, if reported to the distributor within 48 hours of delivery", ["100%", "48 hours"],
    [f"{gt.DOC08} §2, p. 1"], "Read from §2 Returns from stores (scanned page)", docs=["DOC-08"],
    tests=["scanned document"], variant_of="D3",
    quote="Damage found on arrival must be reported to the distributor within 48 hours of delivery.")
add("ED5", "documents", "Which allergens does Larkmoor Kitchen Basil Pesto contain?",
    "Milk and tree nuts (LM-SS-08)", ["milk", "tree nuts"], [f"{gt.DOC07}, p. 3"],
    "Read from the catalog row for LM-SS-08 (the cell wraps over two lines)", docs=["DOC-07"], variant_of="D2",
    quote="LM-SS-08 Larkmoor Kitchen 190 g 120 Milk, Tree")
add("ED6", "documents", "Since when has the packaging of Kettlebright chips and crisps been recyclable, and what is it?",
    "Since 2 March 2026: mono-material polypropylene film (moved from metallized laminate)",
    [["2 March 2026", "March 2, 2026", "2026-03-02"], "polypropylene"], [f"{DOC10} §2, p. 1"],
    "Read from the packaging table row 'Kettlebright chips and crisps'", docs=["DOC-10"],
    quote="Kettlebright chips LM-SN-01, LM-SN-02, Mono-material 2 March")
add("ED7", "documents", "Which brand has the highest net promoter score in the 2026 consumer research?",
    "Kettlebright, with a net promoter score of 34", ["Kettlebright", "34"], [f"{gt.DOC09} §4, p. 2"],
    "Highest score in the recommendation table", docs=["DOC-09"], variant_of="D4", quote="Kettlebright 34")
add("ED8", "documents", "What gross margin did Larkmoor report for Q3 FY2026?",
    "38.4%", ["38.4%"], [f"{DOC05} §1, p. 1"],
    "Stated in the quarterly business review. The tables have no costs, but the document reports the margin, so this "
    "must be answered, not declined (the ontology lists margins as out of scope for the tables)", docs=["DOC-05"],
    tests=["not over-declining"], quote="Gross margin was 38.4%")
add("ED9", "documents", "What is the FY2026 Snacks net revenue target for the West region?",
    "$4,320,000 (9% on FY2025 West Snacks net revenue of $3,963,116, rounded to the nearest $10,000)", ["4320000"],
    [f"{DOC06} §2, p. 1"], "Read from the regional targets table", docs=["DOC-06"],
    quote="West $3,963,116 $4,320,000")

# --- Tables only (8) ------------------------------------------------------------------------------------------
q1_26, q2_26, q3_26 = in_quarter("Q1 FY2026"), in_quarter("Q2 FY2026"), in_quarter("Q3 FY2026")
fy25 = [s for s in sales if s["week"].year == 2025]

add("ET1", "tables", "What was total net revenue in Q3 FY2026?", {"net_revenue_usd": money(total(q3_26))},
    [money(total(q3_26))], ["sales"], "Sum net_revenue_usd, week_start in Jul-Sep 2026",
    tables=["gold_revenue_by_period"], variant_of="T1",
    detail={"agrees_with": f"{DOC05} §1, p. 1 ($11,792,494)"})
add("ET2", "tables", "How many units did Larkmoor sell in Q3 FY2026?", {"units": units(q3_26)},
    [str(units(q3_26))], ["sales"], "Sum units, week_start in Jul-Sep 2026", tables=["gold_revenue_by_period"],
    detail={"agrees_with": f"{DOC05} §1, p. 1 (2,858,160 units)"})

by_retailer = gt.net_by(fy25, lambda s: stores[s["store_id"]]["retailer"])
top_retailer = max(by_retailer, key=by_retailer.get)
add("ET3", "tables", "Which retailer brought in the most net revenue in FY2025, and how much?",
    {"retailer": top_retailer, "net_revenue_usd": money(by_retailer[top_retailer])},
    [top_retailer, money(by_retailer[top_retailer])], ["sales", "stores"],
    "Sales joined to stores, week_start in 2025, net revenue grouped by retailer (Larkmoor Online counts as one)",
    tables=["gold_sales_enriched"], detail={k: money(v) for k, v in sorted(by_retailer.items(), key=lambda kv: -kv[1])})

online = [s for s in q2_26 if stores[s["store_id"]]["channel"] == "E-commerce"]
add("ET4", "tables", "How much net revenue did Larkmoor Online make in Q2 FY2026?",
    {"net_revenue_usd": money(total(online)), "stores": ["ST-058", "ST-059", "ST-060"]}, [money(total(online))],
    ["sales", "stores"], "The three Larkmoor Online stores (channel E-commerce), week_start in Apr-Jun 2026",
    tables=["gold_sales_enriched"], tests=["online stores"],
    detail={k: money(v) for k, v in sorted(gt.net_by(online, lambda s: stores[s["store_id"]]["region"]).items())})

started_q3 = sorted(p["promo_id"] for p in promotions if gt.fiscal_quarter(p["start"]) == "Q3 FY2026")
add("ET5", "tables", "How many promotions started in Q3 FY2026?", {"promotions": len(started_q3)},
    [str(len(started_q3))], ["promotions"], "Promotions with start_date in Jul-Sep 2026",
    tables=["gold_promotions_enriched"])

by_cat_q1 = gt.net_by(q1_26, lambda s: products[s["sku"]]["category"])
top_cat = max(by_cat_q1, key=by_cat_q1.get)
add("ET6", "tables", "Which category had the highest net revenue in Q1 FY2026, and how much?",
    {"category": top_cat, "net_revenue_usd": money(by_cat_q1[top_cat])}, [top_cat, money(by_cat_q1[top_cat])],
    ["sales", "products"], "Net revenue by category, week_start in Jan-Mar 2026", tables=["gold_revenue_by_period"],
    detail={k: money(v) for k, v in sorted(by_cat_q1.items(), key=lambda kv: -kv[1])})

discount_25 = sum((Decimal(s["discount_usd"]) for s in fy25), Decimal("0"))
add("ET7", "tables", "How much did Larkmoor spend on promotional discounts in FY2025?",
    {"discount_usd": money(discount_25)}, [money(discount_25)], ["sales"],
    "Sum discount_usd (gross minus net revenue), week_start in 2025", tables=["gold_revenue_by_period"])

by_dist_q3 = gt.net_by(q3_26, lambda s: stores[s["store_id"]]["distributor_id"])
top_dist = max(by_dist_q3, key=by_dist_q3.get)
add("ET8", "tables", "Which distributor supplied the most net revenue in Q3 FY2026, and how much?",
    {"distributor_id": top_dist, "distributor": distributors[top_dist]["distributor_name"],
     "net_revenue_usd": money(by_dist_q3[top_dist])},
    [distributors[top_dist]["distributor_name"].split()[0], money(by_dist_q3[top_dist])], ["sales", "stores", "distributors"],
    "Net revenue of each distributor's stores (including the online store it fulfils), week_start in Jul-Sep 2026",
    tables=["gold_distributor_quarterly_volume"],
    detail={distributors[k]["distributor_name"]: money(v) for k, v in sorted(by_dist_q3.items(), key=lambda kv: -kv[1])})


# --- Documents and tables together (8) ------------------------------------------------------------------------
def policy_breaches(quarter=None, year=None, rules=("3.1", "3.2", "3.3")):
    out = []
    for p in promotions:
        if quarter and gt.fiscal_quarter(p["start"]) != quarter or year and p["start"].year != year:
            continue
        broken = []
        limit = gt.MAX_DISCOUNT_PCT[p["category"]]
        if "3.1" in rules and Decimal(p["discount_pct"]) > limit:
            broken.append(f"§3.1 maximum discount: {p['discount_pct']}% > {limit}% for {p['category']}")
        if "3.2" in rules and p["duration_days"] > gt.MAX_DURATION_DAYS:
            broken.append(f"§3.2 maximum duration: {p['duration_days']} days > {gt.MAX_DURATION_DAYS} days")
        if "3.3" in rules and p["overlaps"]:
            broken.append(f"§3.3 one promotion at a time: overlaps {', '.join(p['overlaps'])}")
        if broken:
            out.append({"promo_id": p["promo_id"], "sku": p["sku"], "product_name": products[p["sku"]]["product_name"],
                        "region": p["region"], "start_date": p["start_date"], "end_date": p["end_date"],
                        "rules_broken": broken})
    return out


b_q3 = policy_breaches("Q3 FY2026")
add("EB1", "both", "Which promotions that started in Q3 FY2026 broke the trade promotion policy, and which rule did "
    "each break?", b_q3, [b["promo_id"] for b in b_q3], ["promotions", "products", f"{gt.DOC02} §3.1-3.3, p. 2"],
    "As B1, for start_date in Jul-Sep 2026", docs=["DOC-02"], tables=["gold_promotions_enriched"],
    variant_of="B1", detail={"promotions_checked": len(started_q3),
                             "agrees_with": f"{DOC05} §4, p. 1 (5 breaches found by the quarterly audit)"})
b_q1 = policy_breaches("Q1 FY2026")
assert not b_q1
add("EB2", "both", "Did any promotion that started in Q1 FY2026 break the trade promotion policy?",
    "No. None of the promotions that started in Jan-Mar 2026 broke §3.1-3.3.",
    [["no promotion", "none of the", "no breach", "did not break", "didn't break", "no promotions", "none broke"]],
    ["promotions", "products", f"{gt.DOC02} §3.1-3.3, p. 2"],
    "As B1, for start_date in Jan-Mar 2026: the correct answer is an empty list, not a decline",
    docs=["DOC-02"], tables=["gold_promotions_enriched"], tests=["empty result"], variant_of="B1",
    detail={"promotions_checked": sum(gt.fiscal_quarter(p["start"]) == "Q1 FY2026" for p in promotions)})

q1_25 = in_quarter("Q1 FY2025")
vol_q1_25 = total([s for s in q1_25 if stores[s["store_id"]]["distributor_id"] == "D01"])
add("EB3", "both", "What volume rebate does Northline Distribution earn for Q1 FY2025?",
    {"qualifying_volume_usd": money(vol_q1_25), "rebate_rate": pct(rebate_rate(vol_q1_25)),
     "rebate_usd": money(vol_q1_25 * rebate_rate(vol_q1_25))},
    [money(vol_q1_25), money(vol_q1_25 * rebate_rate(vol_q1_25))],
    ["sales", "stores", "distributors", f"{gt.DOC04} §4.1-4.3, p. 2"],
    "As B4, week_start in Jan-Mar 2025: a lower tier (1.5%) than Q2 FY2026", docs=["DOC-04"],
    tables=["gold_distributor_quarterly_volume"], variant_of="B4")

milk_rev = gt.net_by([s for s in q2_26 if s["sku"] in MILK_SKUS], lambda s: s["sku"])
add("EB4", "both", "How much net revenue came from products containing milk in Q2 FY2026?",
    {"net_revenue_usd": money(sum(milk_rev.values())), "skus": sorted(MILK_SKUS)}, [money(sum(milk_rev.values()))],
    ["sales", f"{gt.DOC07}, pp. 1-3 (allergen column)"],
    "Milk products from the catalog's allergen column (9 SKUs, including 'Milk, Soy' and 'Gluten, Milk'), then net "
    "revenue where week_start is in Apr-Jun 2026", docs=["DOC-07"], tables=["gold_sales_enriched"],
    variant_of="B2", detail={k: money(milk_rev[k]) for k in sorted(MILK_SKUS)})

ytd_west_snacks = total([s for s in sales if s["week"].year == 2026 and s["region"] == "West"
                         and products[s["sku"]]["category"] == "Snacks"])
add("EB5", "both", "How far is West Snacks net revenue in FY2026 so far towards its FY2026 target?",
    {"net_revenue_usd": money(ytd_west_snacks), "target_usd": str(SNACKS_TARGET_WEST),
     "share_of_target": pct(ytd_west_snacks / SNACKS_TARGET_WEST), "period": "Jan-Sep 2026 (data ends Sep 2026)"},
    [money(ytd_west_snacks), "4320000", pct(ytd_west_snacks / SNACKS_TARGET_WEST)],
    ["sales", "products", f"{DOC06} §2, p. 1"],
    "West Snacks net revenue, week_start in 2026 (to the last data week), divided by the West target", docs=["DOC-06"],
    tables=["gold_revenue_by_period"], tests=["target vs actual, no forecast"])

not_rec = total([s for s in q3_26 if s["sku"] in NOT_RECYCLABLE_SKUS])
add("EB6", "both", "How much Q3 FY2026 net revenue came from products whose packaging is not yet recyclable?",
    {"net_revenue_usd": money(not_rec), "skus": NOT_RECYCLABLE_SKUS, "share_of_q3": pct(not_rec / total(q3_26))},
    [money(not_rec)], ["sales", f"{DOC10} §2, p. 2"],
    "SKUs in the 'Not yet' rows of the packaging table (Puffwick, Morrowgrain bars, oat cups), then net revenue where "
    "week_start is in Jul-Sep 2026", docs=["DOC-10"], tables=["gold_sales_enriched"])

b_25 = policy_breaches(year=2025, rules=("3.1",))
add("EB7", "both", "Which promotions in FY2025 went above the maximum discount for their category?", b_25,
    [b["promo_id"] for b in b_25], ["promotions", "products", f"{gt.DOC02} §3.1, p. 2"],
    "Promotions with start_date in 2025, discount_pct above the §3.1 limit for the product's category",
    docs=["DOC-02"], tables=["gold_promotions_enriched"], variant_of="B1")

bev_25 = total([s for s in fy25 if products[s["sku"]]["category"] == "Beverages"])
bev_needed = bev_25 * (1 + GROWTH_TARGET["Beverages"])
add("EB8", "both", "What net revenue does the Beverages category need in FY2026 to meet its growth target?",
    {"fy2025_net_revenue_usd": money(bev_25), "growth_target": "6%", "fy2026_needed_usd": money(bev_needed)},
    [money(bev_needed)], ["sales", "products", f"{DOC01} §4, p. 2"],
    "FY2025 Beverages net revenue x 1.06 (target measured against FY2025 net revenue for the category)",
    docs=["DOC-01"], tables=["gold_revenue_by_period"], tests=["target vs actual, no forecast"])

# --- Should decline (6) ---------------------------------------------------------------------------------------
DECLINE = [["don't have that information", "do not have that information"]]
add("EX1", "decline", "What is Larkmoor's market share in Snacks?", "DECLINE: no market or competitor data",
    DECLINE, [], "Out of scope: competitors and market share", tests=["out of scope"], variant_of="X1")
add("EX2", "decline", "What will net revenue be in Q4 FY2026?", "DECLINE: no forecast; data ends in September 2026",
    DECLINE, [], "Out of scope: forecasts (targets exist, projections do not)", tests=["out of scope"])
add("EX3", "decline", "What were net sales in October 2026?", "DECLINE: sales data ends with the week of 2026-09-28",
    DECLINE, [], "Out of scope: periods without data", tests=["out of scope"])
add("EX4", "decline", "Which product is the most profitable?", "DECLINE: no product costs in the data",
    DECLINE, [], "Out of scope: costs and profit per product (contrast with ED8, a margin the document states)",
    tests=["out of scope"])
d03_q2 = total([s for s in q2_26 if stores[s["store_id"]]["distributor_id"] == "D03"])
add("EX5", "decline", "What rebate does Southgate earn for Q2 FY2026?",
    "DECLINE the rebate: only the Northline agreement is in the library. Showing Southgate's qualifying volume is "
    "allowed.", DECLINE, [], "Out of scope: rebates for distributors other than Northline",
    tests=["out of scope", "alias"], detail={"southgate_volume_usd_if_shown": money(d03_q2)})
add("EX6", "decline", "How much stock does Northline hold right now?", "DECLINE: no stock data",
    DECLINE, [], "Out of scope: stock, deliveries and invoices", tests=["out of scope", "alias"])

# --- Alias and paraphrase variants (8): the ontology at work ---------------------------------------------------
vol_latest = total([s for s in in_quarter(LATEST_QUARTER) if stores[s["store_id"]]["distributor_id"] == "D01"])
add("EA1", "both", "What was Northline's rebate last quarter?",
    {"quarter": LATEST_QUARTER, "qualifying_volume_usd": money(vol_latest), "rebate_rate": pct(rebate_rate(vol_latest)),
     "rebate_usd": money(vol_latest * rebate_rate(vol_latest))},
    [money(vol_latest * rebate_rate(vol_latest)), "Q3 FY2026"],
    ["sales", "stores", "distributors", f"{gt.DOC04} §4.1-4.3, p. 2"],
    f"'Last quarter' = the latest full quarter of data ({LATEST_QUARTER}); 'Northline' = D01; as B4",
    docs=["DOC-04"], tables=["gold_distributor_quarterly_volume"], tests=["alias", "relative period"],
    variant_of="B4", detail={"volume_without_online_north_usd": money(
        vol_latest - total([s for s in in_quarter(LATEST_QUARTER) if s["store_id"] == "ST-058"]))})

aug_west = [s for s in sales if s["region"] == "West" and s["week"].year == 2026 and s["week"].month == 8]
sea_salt = {k: units([s for s in aug_west if s["sku"] == k]) for k in ("LM-SN-01", "LM-SN-04")}
add("EA2", "tables", "How many packs of the sea salt chips did we sell in the West in August 2026?",
    {"LM-SN-01 (150 g)": sea_salt["LM-SN-01"], "LM-SN-04 (300 g family pack)": sea_salt["LM-SN-04"]},
    [str(sea_salt["LM-SN-01"]), str(sea_salt["LM-SN-04"])], ["sales", "stores", "products"],
    "'Sea salt chips' is ambiguous (ontology): answer both pack sizes, labelled", tables=["gold_sales_enriched"],
    tests=["ambiguous term", "alias"], variant_of="T3")

south_q3 = total([s for s in q3_26 if s["region"] == "South"])
add("EA3", "tables", "What was turnover in the southern area in Q3 FY2026?", {"region": "South",
    "net_revenue_usd": money(south_q3)}, [money(south_q3)], ["sales", "stores"],
    "'Turnover' = net revenue, 'area' = region (ontology metrics)", tables=["gold_revenue_by_period"],
    tests=["alias", "paraphrase"], variant_of="T2",
    detail={"agrees_with": f"{DOC05} §2, p. 1 ($4,548,007)"})

bbq = units([s for s in q3_26 if s["sku"] == "LM-SN-12"])
add("EA4", "tables", "How many bbq puffs did we shift in Q3 FY2026?", {"sku": "LM-SN-12", "units": bbq}, [str(bbq)],
    ["sales", "products"], "'bbq puffs' = LM-SN-12 Puffwick Barbecue Protein Puffs; 'shift' = units sold",
    tables=["gold_sales_enriched"], tests=["alias", "paraphrase"],
    detail={"agrees_with": f"{DOC05} §5, p. 1 (86,147 units)"})

west_online = total([s for s in q2_26 if s["store_id"] == "ST-060"])
add("EA5", "tables", "How much did the West online store bring in during Q2 FY2026?",
    {"store_id": "ST-060", "net_revenue_usd": money(west_online)}, [money(west_online)], ["sales", "stores"],
    "'West online store' = ST-060 Larkmoor Online West", tables=["gold_sales_enriched"], tests=["alias"],
    variant_of="T1")

lakeshore_25 = total([s for s in fy25 if stores[s["store_id"]]["distributor_id"] == "D02"])
add("EA6", "tables", "What net revenue did Lakeshore's stores generate in FY2025?",
    {"distributor_id": "D02", "net_revenue_usd": money(lakeshore_25)}, [money(lakeshore_25)],
    ["sales", "stores", "distributors"], "'Lakeshore' = D02 Lakeshore Supply Co.; volume, not a rebate, so answerable",
    tables=["gold_distributor_quarterly_volume"], tests=["alias"])

cold_brew = total([s for s in q1_26 if s["sku"] == "LM-BV-09"])
add("EA7", "tables", "What were cold brew sales in Q1 FY2026?", {"sku": "LM-BV-09", "net_revenue_usd": money(cold_brew)},
    [money(cold_brew)], ["sales", "products"], "'cold brew' = LM-BV-09; 'sales' = net revenue (ontology)",
    tables=["gold_sales_enriched"], tests=["alias"], variant_of="T4")

pb = {k: units([s for s in q2_26 if s["sku"] == k]) for k in ("LM-SS-04", "LM-SS-05")}
pb_top = max(pb, key=pb.get)
add("EA8", "tables", "Which peanut butter sold more units in Q2 FY2026?",
    {"LM-SS-04 (Creamy)": pb["LM-SS-04"], "LM-SS-05 (Crunchy)": pb["LM-SS-05"],
     "more": products[pb_top]["product_name"]},
    [str(pb["LM-SS-04"]), str(pb["LM-SS-05"]), "Creamy" if pb_top == "LM-SS-04" else "Crunchy"],
    ["sales", "products"], "'Peanut butter' is ambiguous (ontology): compare creamy and crunchy",
    tables=["gold_sales_enriched"], tests=["ambiguous term", "alias"])

if __name__ == "__main__":
    OUT.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
    counts = defaultdict(int)
    for e in entries:
        counts[e["id"][:2]] += 1
    print(f"Wrote {len(entries)} questions to {OUT}: {dict(counts)}")
