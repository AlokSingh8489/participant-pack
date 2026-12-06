"""Task 2.2c stage 2: the metric view DDL is generated from the ontology and matches the gold table."""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src" / "metric_view"))

import build_metric_view as bmv  # noqa: E402

ONTO = yaml.safe_load(bmv.ONTOLOGY.read_text())
MV = bmv.metric_view_yaml(ONTO, "ai_workshop", "as1063")
GOLD_SQL = (ROOT / "src" / "pipeline" / "gold.sql").read_text()


def gold_columns(table: str) -> set:
    block = re.search(rf"MATERIALIZED VIEW {table} \((.*?)\n\)\nCOMMENT", GOLD_SQL, re.S)
    return {line.split()[0] for line in block.group(1).strip().splitlines() if not line.strip().startswith("CONSTRAINT")}


def test_generated_ddl_is_up_to_date():
    expected = bmv.ddl(ONTO, bmv.bundle_default("catalog"), bmv.bundle_default("schema"))
    assert bmv.OUTPUT.read_text() == expected, "Re-run: python3 scripts/build_metric_view.py"


def test_measures_are_the_ontology_metrics_on_the_source_table():
    source = ONTO["metric_view"]["source_table"]
    wanted = [m["id"] for m in ONTO["metrics"] if m["source_table"] == source]
    assert [m["name"] for m in MV["measures"]] == wanted
    assert "qualifying_volume" not in wanted and "net_revenue" in wanted


def test_dimensions_and_measures_use_source_columns():
    columns = gold_columns(ONTO["metric_view"]["source_table"])
    for d in MV["dimensions"]:
        assert d["expr"] in columns, d["name"]
    for m in MV["measures"]:
        used = set(re.findall(r"\b(?:[a-z_]+_usd|units|is_promo)\b", m["expr"]))
        assert used and used <= columns, m["name"]


def test_names_are_unique_and_measures_do_not_shadow_columns():
    names = [x["name"] for x in MV["dimensions"] + MV["measures"]]
    assert len(names) == len(set(names))
    columns = gold_columns(ONTO["metric_view"]["source_table"])
    assert not {m["name"] for m in MV["measures"]} & columns


def test_everything_is_described_for_genie():
    for x in MV["dimensions"] + MV["measures"]:
        assert x.get("display_name") and x.get("comment"), x["name"]


def test_ddl_targets_the_project_schema():
    text = bmv.OUTPUT.read_text()
    assert "CREATE OR REPLACE VIEW ai_workshop.as1063.mv_sales_metrics\nWITH METRICS\nLANGUAGE YAML" in text
    assert "source: ai_workshop.as1063.gold_sales_enriched" in text


def test_job_and_ci_run_the_ddl_after_the_pipeline():
    job = (ROOT / "resources" / "metric_view.yml").read_text()
    assert "python_file: ../src/metric_view/create_metric_view.py" in job
    assert "${workspace.file_path}/src/metric_view/mv_sales_metrics.sql" in job
    # The deploy service principal has no Databricks SQL access entitlement: no SQL-warehouse tasks.
    assert "sql_task" not in job and "warehouse_id" not in job
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    assert ci.index("bundle run -t workshop larkmoor_pipeline") < ci.index("bundle run -t workshop metric_view_job")


def test_runner_strips_comments_and_keeps_the_statement():
    import create_metric_view as runner

    statement = runner.statement_from(bmv.OUTPUT.read_text())
    assert statement.startswith("CREATE OR REPLACE VIEW ai_workshop.as1063.mv_sales_metrics")
    assert statement.endswith("$$") and "-- GENERATED" not in statement
