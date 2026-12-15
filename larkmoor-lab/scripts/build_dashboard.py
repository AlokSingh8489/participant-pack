"""Task 3.4: generate the AI/BI dashboard src/dashboard/larkmoor_sales.lvdash.json (SAD section 3.5).

The dashboard is written as code, like the Genie space: this script holds the datasets, pages and widgets, and
writes the serialized dashboard (the format of a dashboard exported from the UI: datasets, pages, layout of
widgets with spec versions counter 2, bar 3, table 1, filter-multi-select 2). The bundle deploys and publishes it
(resources/dashboard.yml). Queries name tables without catalog or schema: the bundle sets dataset_catalog and
dataset_schema, so no schema name is in the file.

Pages:
1. Net revenue: KPI tiles, quarterly trend by category, region x category breakdown.
2. Promotions: promotion count, discount spend, promo share of net revenue by category, promotions per quarter by
   mechanic, the promotion list.
Global filters (all pages): region, category, quarter. On promotion widgets, quarter is the quarter the promotion
starts in (the policy's audit rule, doc 02 §4).

    python3 scripts/build_dashboard.py           # rewrite the .lvdash.json
    python3 scripts/build_dashboard.py --check   # exit 1 if it is out of date
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "dashboard" / "larkmoor_sales.lvdash.json"

# --- Datasets: one per gold table, with the columns the widgets use ------------------------------------------
DATASETS = {
    "revenue": {
        "displayName": "Net revenue by quarter, region and category",
        "table": "gold_revenue_by_period",
        "columns": ["fiscal_year", "fiscal_quarter", "fiscal_quarter_start", "region", "category", "units",
                    "gross_revenue_usd", "discount_usd", "net_revenue_usd", "promo_net_revenue_usd"],
    },
    "promotions": {
        "displayName": "Promotions",
        "table": "gold_promotions_enriched",
        # The start quarter is renamed so the quarter filter applies to both datasets.
        "columns": ["promo_id", "sku", "product_name", "brand", "category", "region", "start_date", "end_date",
                    "discount_pct", "mechanic", "duration_days", "start_fiscal_quarter AS fiscal_quarter",
                    "start_fiscal_quarter_start AS fiscal_quarter_start", "overlaps_other_promo",
                    "overlapping_promo_ids", "promo_units", "promo_discount_usd", "promo_net_revenue_usd"],
    },
}
FILTERS = [("region", "Region"), ("category", "Category"), ("fiscal_quarter", "Quarter (promotions: start quarter)")]


def wid(*parts: str) -> str:
    """Stable 8-hex ids, so regenerating gives the same file."""
    return hashlib.md5("/".join(parts).encode()).hexdigest()[:8]


def dataset_json(key: str) -> dict:
    d = DATASETS[key]
    lines = ["SELECT\n"] + [f"  {c}{',' if i < len(d['columns']) - 1 else ''}\n" for i, c in enumerate(d["columns"])]
    lines.append(f"FROM {d['table']}\n")
    return {"name": wid("dataset", key), "displayName": d["displayName"], "queryLines": lines}


def field(name: str, expression: str) -> dict:
    return {"name": name, "expression": expression}


def query(dataset: str, fields: list, disaggregated: bool = False) -> list:
    return [{"name": "main_query", "query": {"datasetName": wid("dataset", dataset), "fields": fields,
                                             "disaggregated": disaggregated}}]


def frame(title: str, description: str = "") -> dict:
    out = {"showTitle": True, "title": title}
    if description:
        out.update({"showDescription": True, "description": description})
    return out


def position(x, y, width, height) -> dict:
    return {"x": x, "y": y, "width": width, "height": height}


def textbox(page: str, text: str, pos: dict) -> dict:
    return {"widget": {"name": wid(page, "text", text[:20]), "multilineTextboxSpec": {"lines": [text]}},
            "position": pos}


def counter(page: str, title: str, dataset: str, name: str, expression: str, pos: dict, description="") -> dict:
    return {"widget": {"name": wid(page, title), "queries": query(dataset, [field(name, expression)]),
                       "spec": {"version": 2, "widgetType": "counter",
                                "encodings": {"value": {"fieldName": name, "displayName": title}},
                                "frame": frame(title, description)}},
            "position": pos}


def bar(page: str, title: str, dataset: str, x: tuple, y: tuple, color: tuple, pos: dict, x_temporal=False,
        description="") -> dict:
    """x, y, color: (name, expression, display name)."""
    fields = [field(x[0], x[1]), field(y[0], y[1]), field(color[0], color[1])]
    return {"widget": {"name": wid(page, title), "queries": query(dataset, fields),
                       "spec": {"version": 3, "widgetType": "bar",
                                "encodings": {
                                    "x": {"fieldName": x[0], "displayName": x[2],
                                          "scale": {"type": "temporal" if x_temporal else "categorical"}},
                                    "y": {"fieldName": y[0], "displayName": y[2], "scale": {"type": "quantitative"}},
                                    "color": {"fieldName": color[0], "displayName": color[2],
                                              "scale": {"type": "categorical"}},
                                    "label": {"show": False}},
                                "frame": frame(title, description)}},
            "position": pos}


TYPES = {"string": ("string", "left"), "date": ("datetime", "right"), "integer": ("number", "right"),
         "float": ("number", "right"), "boolean": ("string", "left")}


def table(page: str, title: str, dataset: str, columns: list, pos: dict, description="") -> dict:
    """columns: (field name, title, type, number format or None)."""
    encodings = []
    for order, (name, col_title, kind, number_format) in enumerate(columns):
        display_as, align = TYPES[kind]
        col = {"fieldName": name, "displayName": col_title, "title": col_title, "type": kind, "displayAs": display_as,
               "alignContent": align, "visible": True, "order": 100000 + order, "allowSearch": kind == "string",
               "allowHTML": False, "highlightLinks": False, "useMonospaceFont": False, "preserveWhitespace": False,
               "booleanValues": ["false", "true"], "imageUrlTemplate": "{{ @ }}", "imageTitleTemplate": "{{ @ }}",
               "imageWidth": "", "imageHeight": "", "linkUrlTemplate": "{{ @ }}", "linkTextTemplate": "{{ @ }}",
               "linkTitleTemplate": "{{ @ }}", "linkOpenInNewTab": True}
        if number_format:
            col["numberFormat"] = number_format
        if kind == "date":
            col["dateTimeFormat"] = "YYYY-MM-DD"
        encodings.append(col)
    fields = [field(c[0], f"`{c[0]}`") for c in columns]
    return {"widget": {"name": wid(page, title), "queries": query(dataset, fields, disaggregated=True),
                       "spec": {"version": 1, "widgetType": "table", "allowHTMLByDefault": False, "condensed": True,
                                "encodings": {"columns": encodings}, "frame": frame(title, description)}},
            "position": pos}


def multi_select(column: str, title: str, pos: dict) -> dict:
    """One filter over every dataset that has the column, as the UI writes it."""
    queries, encodings = [], []
    for key in DATASETS:
        qname = f"filter_{key}_{column}"
        queries.append({"name": qname, "query": {"datasetName": wid("dataset", key), "disaggregated": False, "fields": [
            field(column, f"`{column}`"),
            field(f"{column}_associativity", "COUNT_IF(`associative_filter_predicate_group`)")]}})
        encodings.append({"fieldName": column, "displayName": title, "queryName": qname})
    return {"widget": {"name": wid("filters", column), "queries": queries,
                       "spec": {"version": 2, "widgetType": "filter-multi-select", "encodings": {"fields": encodings},
                                "frame": frame(title)}},
            "position": pos}


SUM_NET = ("sum(net_revenue_usd)", "SUM(`net_revenue_usd`)", "Net revenue (USD)")
QUARTER_X = ("quarterly(fiscal_quarter_start)", 'DATE_TRUNC("QUARTER", `fiscal_quarter_start`)', "Quarter")
CATEGORY = ("category", "`category`", "Category")


def revenue_page() -> dict:
    p = "revenue"
    layout = [
        textbox(p, "## Net revenue\nNet revenue is revenue after promotional discounts. Weekly sales from January "
                   "2025 to September 2026; a week counts in the quarter it starts in. Use the filters to pick "
                   "regions, categories and quarters.", position(0, 0, 6, 2)),
        counter(p, "Net revenue (USD)", "revenue", "sum(net_revenue_usd)", "SUM(`net_revenue_usd`)",
                position(0, 2, 2, 3)),
        counter(p, "Units sold", "revenue", "sum(units)", "SUM(`units`)", position(2, 2, 2, 3)),
        counter(p, "Promo share of net revenue (%)", "revenue", "promo_share_pct",
                "SUM(`promo_net_revenue_usd`) * 100 / SUM(`net_revenue_usd`)", position(4, 2, 2, 3),
                "Net revenue sold under a promotion, as a share of all net revenue"),
        bar(p, "Net revenue by quarter", "revenue", QUARTER_X, SUM_NET, CATEGORY, position(0, 5, 6, 6),
            x_temporal=True, description="Stacked by category"),
        bar(p, "Net revenue by region and category", "revenue", ("region", "`region`", "Region"), SUM_NET, CATEGORY,
            position(0, 11, 6, 6)),
    ]
    return {"name": wid("page", p), "displayName": "Net revenue", "layout": layout, "pageType": "PAGE_TYPE_CANVAS"}


def promotions_page() -> dict:
    p = "promotions"
    layout = [
        textbox(p, "## Promotions\nOne row per promotion: one product in one region for a fixed period. A promotion "
                   "belongs to the quarter it starts in. Policy limits (maximum discount and duration) are in the "
                   "trade promotion policy (doc 02); ask the chatbot to check promotions against them.",
                position(0, 0, 6, 2)),
        counter(p, "Promotions", "promotions", "countdistinct(promo_id)", "COUNT(DISTINCT `promo_id`)",
                position(0, 2, 2, 3), "Promotions starting in the selected quarters"),
        counter(p, "Promotional discount spend (USD)", "revenue", "sum(discount_usd)", "SUM(`discount_usd`)",
                position(2, 2, 2, 3), "Discounts given on sales in the selected quarters"),
        counter(p, "Average discount (%)", "promotions", "avg(discount_pct)", "AVG(`discount_pct`)",
                position(4, 2, 2, 3)),
        bar(p, "Promo share of net revenue by category (%)", "revenue", CATEGORY,
            ("promo_share_pct", "SUM(`promo_net_revenue_usd`) * 100 / SUM(`net_revenue_usd`)", "Promo share (%)"),
            CATEGORY, position(0, 5, 3, 6)),
        bar(p, "Promotions by start quarter and mechanic", "promotions", QUARTER_X,
            ("countdistinct(promo_id)", "COUNT(DISTINCT `promo_id`)", "Promotions"),
            ("mechanic", "`mechanic`", "Mechanic"), position(3, 5, 3, 6), x_temporal=True),
        table(p, "Promotion list", "promotions", [
            ("promo_id", "Promotion", "string", None), ("product_name", "Product", "string", None),
            ("sku", "SKU", "string", None), ("category", "Category", "string", None),
            ("region", "Region", "string", None), ("fiscal_quarter", "Start quarter", "string", None),
            ("start_date", "Start", "date", None), ("end_date", "End", "date", None),
            ("discount_pct", "Discount %", "integer", "0"), ("duration_days", "Days", "integer", "0"),
            ("mechanic", "Mechanic", "string", None), ("overlaps_other_promo", "Overlaps another", "boolean", None),
            ("promo_units", "Units", "integer", "0,0"), ("promo_discount_usd", "Discount (USD)", "float", "$0,0.00"),
            ("promo_net_revenue_usd", "Net revenue (USD)", "float", "$0,0.00")],
            position(0, 11, 6, 9), "Compare Discount % and Days with the limits in doc 02"),
    ]
    return {"name": wid("page", p), "displayName": "Promotions", "layout": layout, "pageType": "PAGE_TYPE_CANVAS"}


def filters_page() -> dict:
    layout = [multi_select(column, title, position(0, i * 2, 1, 2)) for i, (column, title) in enumerate(FILTERS)]
    return {"name": wid("page", "filters"), "displayName": "Filters", "layout": layout,
            "pageType": "PAGE_TYPE_GLOBAL_FILTERS"}


def dashboard() -> dict:
    return {"datasets": [dataset_json(k) for k in DATASETS],
            "pages": [revenue_page(), promotions_page(), filters_page()],
            "uiSettings": {"theme": {"widgetHeaderAlignment": "ALIGNMENT_UNSPECIFIED"}, "applyModeEnabled": False}}


def render() -> str:
    return json.dumps(dashboard(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the file is out of date")
    args = parser.parse_args()
    text = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date: run python3 scripts/build_dashboard.py")
            return 1
        print(f"{OUTPUT.relative_to(ROOT)} is up to date")
        return 0
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(text)
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
