"""Task 3.4: the AI/BI dashboard: generated file up to date, valid references, the pages and filters of SAD 3.5,
bundle wiring and the post-deploy check. Runs offline."""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_dashboard  # noqa: E402
import check_dashboard  # noqa: E402

DASH = json.loads(build_dashboard.OUTPUT.read_text())
GOLD_SQL = (ROOT / "src" / "pipeline" / "gold.sql").read_text()
DATASETS = {d["name"]: d for d in DASH["datasets"]}
PAGES = {p["displayName"]: p for p in DASH["pages"]}


def gold_columns(table: str) -> set:
    """Column names declared in the CREATE ... MATERIALIZED VIEW <table> ( ... ) block of gold.sql."""
    block = GOLD_SQL.split(f"MATERIALIZED VIEW {table} (", 1)[1].split("\n)", 1)[0]
    return set(re.findall(r"^\s+([a-z_]+) [A-Z]+", block, re.M))


def output_columns(dataset: dict) -> set:
    lines = [line.strip().rstrip(",") for line in dataset["queryLines"][1:-1]]
    return {line.split(" AS ")[-1] for line in lines}


def widgets(page: dict) -> list:
    return [item["widget"] for item in page["layout"]]


def test_file_is_generated_and_up_to_date():
    assert build_dashboard.OUTPUT.read_text() == build_dashboard.render(), "Re-run: python3 scripts/build_dashboard.py"


def test_datasets_read_existing_gold_columns_without_naming_the_schema():
    for spec in build_dashboard.DATASETS.values():
        sources = {c.split(" AS ")[0] for c in spec["columns"]}
        assert sources <= gold_columns(spec["table"]), sources - gold_columns(spec["table"])
    for d in DASH["datasets"]:
        sql = "".join(d["queryLines"])
        assert "as1063" not in sql and "ai_workshop" not in sql and "." not in sql.split("FROM")[1]


def test_every_widget_query_uses_its_dataset_columns():
    for page in DASH["pages"]:
        for w in widgets(page):
            for q in w.get("queries", []):
                dataset = DATASETS[q["query"]["datasetName"]]
                for f in q["query"]["fields"]:
                    used = set(re.findall(r"`([^`]+)`", f["expression"])) - {"associative_filter_predicate_group"}
                    assert used <= output_columns(dataset), (w["name"], used)


def test_encodings_point_at_fields_their_query_returns():
    for page in DASH["pages"]:
        for w in widgets(page):
            if "spec" not in w:
                continue
            names = {f["name"] for q in w["queries"] for f in q["query"]["fields"]}
            enc = w["spec"]["encodings"]
            refs = [e["fieldName"] for e in enc.get("fields", []) + enc.get("columns", [])]
            refs += [v["fieldName"] for k, v in enc.items() if isinstance(v, dict) and "fieldName" in v]
            assert refs and set(refs) <= names, w["name"]
            for e in enc.get("fields", []):  # filters: each encoding names one of the widget's queries
                assert e["queryName"] in {q["name"] for q in w["queries"]}


def test_widget_versions_match_an_exported_dashboard():
    versions = {"counter": 2, "bar": 3, "table": 1, "filter-multi-select": 2}
    for page in DASH["pages"]:
        for w in widgets(page):
            if "spec" in w:
                assert versions[w["spec"]["widgetType"]] == w["spec"]["version"]


def test_pages_hold_what_sad_3_5_asks_for():
    assert [p["pageType"] for p in DASH["pages"]] == ["PAGE_TYPE_CANVAS", "PAGE_TYPE_CANVAS", "PAGE_TYPE_GLOBAL_FILTERS"]
    titles = {name: [w["spec"]["frame"]["title"] for w in widgets(p) if "spec" in w] for name, p in PAGES.items()}
    assert {"Net revenue (USD)", "Units sold", "Promo share of net revenue (%)", "Net revenue by quarter",
            "Net revenue by region and category"} == set(titles["Net revenue"])
    assert {"Promotions", "Promotional discount spend (USD)", "Promo share of net revenue by category (%)",
            "Promotion list"} <= set(titles["Promotions"])


def test_global_filters_region_category_quarter_apply_to_both_datasets():
    filters = widgets(PAGES["Filters"])
    assert [w["spec"]["encodings"]["fields"][0]["fieldName"] for w in filters] == ["region", "category", "fiscal_quarter"]
    for w in filters:
        assert {q["query"]["datasetName"] for q in w["queries"]} == set(DATASETS)


def test_layout_fits_the_grid_without_overlaps():
    for page in DASH["pages"]:
        cells = set()
        for item in page["layout"]:
            pos = item["position"]
            assert pos["x"] >= 0 and pos["width"] >= 1 and pos["x"] + pos["width"] <= 6
            box = {(x, y) for x in range(pos["x"], pos["x"] + pos["width"]) for y in range(pos["y"], pos["y"] + pos["height"])}
            assert not cells & box, (page["displayName"], item["widget"]["name"])
            cells |= box
    names = [w["name"] for p in DASH["pages"] for w in widgets(p)]
    assert len(names) == len(set(names))


def test_bundle_deploys_the_file_with_catalog_schema_and_warehouse():
    res = yaml.safe_load((ROOT / "resources" / "dashboard.yml").read_text())["resources"]["dashboards"]["sales_dashboard"]
    assert (ROOT / "resources" / res["file_path"]).resolve() == build_dashboard.OUTPUT
    assert res["dataset_catalog"] == "${var.catalog}" and res["dataset_schema"] == "${var.schema}"
    assert res["warehouse_id"] == "${var.warehouse_id}" and res["display_name"] == "Larkmoor sales (${var.schema})"
    assert res["embed_credentials"] is False


def test_post_deploy_check_covers_every_dataset_and_runs_after_deploy():
    assert set(check_dashboard.dataset_queries()) == set(check_dashboard.CHECKS)
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    assert ci.index("bundle deploy -t workshop") < ci.index('check_dashboard.py --title "Larkmoor sales (as1063)"')


def test_resource_keys_are_unique_across_resource_types():
    """The bundle refuses a key used twice, even under different types (the dashboard first reused larkmoor_sales,
    the Genie space's key); bundle validate needs workspace access, so this catches it offline."""
    seen = {}
    for path in sorted((ROOT / "resources").glob("*.yml")):
        for kind, items in (yaml.safe_load(path.read_text()).get("resources") or {}).items():
            for key in items or {}:
                assert key not in seen, f"{key} in {kind} ({path.name}) and {seen[key]}"
                seen[key] = f"{kind} ({path.name})"
