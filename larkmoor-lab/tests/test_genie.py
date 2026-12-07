"""Task 2.6: the Genie space definition is generated, valid for the serialized_space format, and complete."""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_genie_space as bgs  # noqa: E402
import check_genie  # noqa: E402

SPACE = yaml.safe_load(bgs.SPACE.read_text())
ONTO = yaml.safe_load(bgs.ONTOLOGY.read_text())
BODY = json.loads(bgs.OUTPUT.read_text())
GOLD_SQL = (ROOT / "src" / "pipeline" / "gold.sql").read_text()
EXPECTED = {a["id"]: a for a in json.loads((ROOT / "tests" / "eval" / "expected_answers.json").read_text())}


def gold_columns(table: str) -> set:
    block = re.search(rf"MATERIALIZED VIEW {table} \((.*?)\n\)\nCOMMENT", GOLD_SQL, re.S)
    return {line.split()[0] for line in block.group(1).strip().splitlines() if not line.strip().startswith("CONSTRAINT")}


def test_generated_file_is_up_to_date():
    assert bgs.OUTPUT.read_text() == bgs.render(), "Re-run: python3 scripts/build_genie_space.py"


def test_format_rules_ids_sorting_and_limits():
    ids = []

    def sorted_by(items, key):
        values = [key(i) for i in items]
        assert values == sorted(values)

    assert BODY["version"] == 2
    for path in (("config", "sample_questions"), ("instructions", "text_instructions"),
                 ("instructions", "example_question_sqls"), ("instructions", "join_specs"), ("benchmarks", "questions")):
        items = BODY[path[0]][path[1]]
        sorted_by(items, lambda i: i["id"])
        ids += [i["id"] for i in items]
    assert all(re.fullmatch(r"[0-9a-f]{32}", i) for i in ids)
    assert len(ids) == len(set(ids))
    sorted_by(BODY["data_sources"]["tables"], lambda t: t["identifier"])
    for table in BODY["data_sources"]["tables"]:
        sorted_by(table.get("column_configs", []), lambda c: c["column_name"])
    assert len(BODY["instructions"]["text_instructions"]) == 1
    for join in BODY["instructions"]["join_specs"]:
        assert len(join["sql"]) == 2 and re.fullmatch(r"--rt=FROM_RELATIONSHIP_TYPE_(MANY|ONE)_TO_(MANY|ONE)--", join["sql"][1])
    strings = [s for s in json.dumps(BODY).split('"') if s]
    assert max(len(s) for s in strings) < 25000


def test_sources_are_the_gold_tables_and_the_metric_view_in_my_schema():
    identifiers = [t["identifier"] for t in BODY["data_sources"]["tables"]]
    assert identifiers == sorted(f"ai_workshop.as1063.{t}" for t in SPACE["tables"])
    assert all(t.startswith("gold_") for t in SPACE["tables"])
    assert [m["identifier"] for m in BODY["data_sources"]["metric_views"]] == ["ai_workshop.as1063.mv_sales_metrics"]


def test_column_configs_name_real_columns_and_carry_ontology_synonyms():
    for table in BODY["data_sources"]["tables"]:
        name = table["identifier"].split(".")[-1]
        columns = gold_columns(name)
        for config in table.get("column_configs", []):
            assert config["column_name"] in columns, (name, config["column_name"])
    sales = {c["column_name"]: c for t in BODY["data_sources"]["tables"] if t["identifier"].endswith("gold_sales_enriched")
             for c in t["column_configs"]}
    assert {"revenue", "sales", "turnover"} <= set(sales["net_revenue_usd"]["synonyms"])
    assert "quarter" in sales["fiscal_quarter"]["synonyms"]
    assert sales["distributor_name"]["enable_entity_matching"] is True
    volume = [t for t in BODY["data_sources"]["tables"] if t["identifier"].endswith("gold_distributor_quarterly_volume")][0]
    assert "rebate volume" in volume["column_configs"][2]["synonyms"]


def test_instruction_carries_every_alias_ambiguous_term_and_the_fiscal_rule():
    text = "".join(BODY["instructions"]["text_instructions"][0]["content"])
    for entities in ONTO["aliases"].values():
        for aliases in entities.values():
            assert all(repr(a) in text for a in aliases)
    assert "'Northline': distributor_id = 'D01'" in text
    assert "'sea salt chips 150g', 'sea salt chips 150 g', 'sea salt kettle chips 150g': sku = 'LM-SN-01'" in text
    assert all(f"'{t['term']}'" in text for t in ONTO["ambiguous_terms"])
    assert "week_start" in text and "Q3 FY2026" in text
    assert "NOT in the tables" in text  # ADR-0001: no policy values in Genie either


def test_no_policy_values_are_written_into_the_space():
    """ADR-0001/0004: thresholds come from documents at question time. Example SQL may only use values the example
    question itself states."""
    for example in SPACE["examples"]:
        numbers = set(re.findall(r"(?<![\w-])\d+(?:\.\d+)?(?![\w-])", example["sql"])) - {"2", "4", "5", "2025", "2026"}
        assert numbers <= set(re.findall(r"\d+(?:\.\d+)?", example["question"])), example["question"]


def test_about_eight_examples_none_of_them_a_graded_question():
    assert 8 <= len(SPACE["examples"]) <= 10
    graded = {a["question"].lower() for a in EXPECTED.values()} | {b["question"].lower() for b in SPACE["benchmarks"]}
    assert not graded & {e["question"].lower() for e in SPACE["examples"]}


def test_benchmarks_cover_t1_to_t4_with_alias_phrasings_and_reference_sql():
    answers = {b["answer"] for b in SPACE["benchmarks"]}
    assert {"T1", "T2", "T3", "T4"} <= answers
    for answer in answers:
        assert answer in EXPECTED and answer in SPACE["answer_sql"]
        assert sum(1 for b in SPACE["benchmarks"] if b["answer"] == answer and "alias" in b["id"]) >= 1
    for t in ("T1", "T2", "T3", "T4"):
        assert any(b["question"] == EXPECTED[t]["question"] for b in SPACE["benchmarks"])
    alias_questions = " ".join(b["question"] for b in SPACE["benchmarks"] if "alias" in b["id"])
    assert "Northline" in alias_questions and "sea salt chips 150g" in alias_questions


def test_answer_check_matches_numbers_within_a_cent_and_regions_by_name():
    t2 = EXPECTED["T2"]["answer"]
    assert check_genie.required_values(t2) == ["South", "15697931.17"]
    assert check_genie.missing(t2, [["South", "15697931.1700"]]) == []
    assert check_genie.missing(t2, [["south", 15697931.165]]) == []
    assert check_genie.missing(t2, [["North", "15697931.17"]]) == ["South"]
    t4 = EXPECTED["T4"]["answer"]
    assert len(check_genie.required_values(t4)) == 3  # the three net revenues
    assert check_genie.missing(EXPECTED["T3"]["answer"], [["LM-SN-01", "11681"]]) == []
    assert check_genie.missing(EXPECTED["B4"]["answer"], [["D01", "2393649.38"]]) == []
    assert check_genie.missing(EXPECTED["T1"]["answer"], []) == ["11562551.25"]


def test_bundle_deploys_the_generated_file_and_ci_asks_it_after_deploy():
    resource = yaml.safe_load((ROOT / "resources" / "genie.yml").read_text())["resources"]["genie_spaces"]["larkmoor_sales"]
    assert resource["file_path"] == "../src/genie/larkmoor.geniespace.json"
    assert resource["warehouse_id"] == "${var.warehouse_id}"
    assert resource["title"] == "Larkmoor sales (${var.schema})"
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    assert ci.index("bundle run -t workshop larkmoor_pipeline") < ci.index('check_genie.py --title "Larkmoor sales (as1063)"')
