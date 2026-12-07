"""Task 2.6: generate the Genie space definition from src/genie/genie_space.yaml and ontology/larkmoor.yaml.

Output: src/genie/larkmoor.geniespace.json, the space's serialized_space (format version 2), deployed by the bundle
(resources/genie.yml, file_path). The file is committed; tests/test_genie.py fails if it is out of date.

What comes from where:
- genie_space.yaml: tables, metric view, entity matching columns, joins, instructions, example SQL, sample
  questions, benchmarks (graded questions and alias phrasings, with reference SQL).
- ontology: metric synonyms (on the measure columns), dimension synonyms (metric_view section), entity aliases and
  ambiguous terms, the fiscal rule and out-of-scope topics (rendered into the one text instruction).

Format rules (Genie conversation API docs): ids are 32 lowercase hex characters; every list with ids or identifiers
is sorted by them; at most one text instruction; text and SQL are arrays of lines.

    python3 scripts/build_genie_space.py            # rewrite the JSON
    python3 scripts/build_genie_space.py --check    # exit 1 if it is out of date
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "src" / "genie" / "genie_space.yaml"
ONTOLOGY = ROOT / "ontology" / "larkmoor.yaml"
OUTPUT = ROOT / "src" / "genie" / "larkmoor.geniespace.json"

# Ontology entity type -> the column a resolved alias filters on.
ALIAS_COLUMN = {
    "Distributor": "distributor_id",
    "Store": "store_id",
    "Product": "sku",
    "Category": "category",
    "Region": "region",
    "Channel": "channel",
    "Mechanic": "mechanic",
    "FiscalQuarter": "fiscal_quarter",
    "FiscalYear": "fiscal_year",
}


def bundle_default(variable: str) -> str:
    config = yaml.safe_load((ROOT / "databricks.yml").read_text())
    return str(config["variables"][variable]["default"])


def hex_id(*parts: str) -> str:
    """Stable 32-character lowercase hex id, so regenerating does not change ids."""
    return hashlib.md5("|".join(parts).encode()).hexdigest()


def lines(text: str) -> list:
    """'a\\nb\\n' -> ['a\\n', 'b\\n'], the line-array form the format uses."""
    return text.strip("\n").splitlines(keepends=True) or [""]


def alias_value(entity_type: str, entity_id: str) -> str:
    if entity_type == "FiscalYear":
        return f"fiscal_year = {entity_id.removeprefix('FY')}"
    return f"{ALIAS_COLUMN[entity_type]} = '{entity_id}'"


def instruction_text(space: dict, onto: dict) -> str:
    out = [space["instructions"].rstrip("\n"), ""]
    fiscal = onto["fiscal"]
    out += [
        "Fiscal calendar:",
        f"- {fiscal['financial_year']} {fiscal['week_rule']}",
        f"- Data runs from the week of {fiscal['data_first_week']} to the week of {fiscal['data_last_week']}. "
        f"The latest quarter is {fiscal['latest_quarter']}. {fiscal['note']}",
        "",
        "Names people use, and what they mean (resolve these before writing SQL):",
    ]
    for entity_type, entities in onto["aliases"].items():
        for entity_id, aliases in entities.items():
            out.append(f"- {', '.join(repr(a) for a in aliases)}: {alias_value(entity_type, entity_id)}")
    out += ["", "Ambiguous names (cover every match, labelled, or ask which one is meant):"]
    for term in onto["ambiguous_terms"]:
        ids = ", ".join(f"'{i}'" for i in term["ids"])
        out.append(f"- '{term['term']}': {ALIAS_COLUMN[term['type']]} IN ({ids}). {term['guidance']}")
    out += ["", "Not in this data (say so instead of answering):"]
    for topic in onto["out_of_scope"]:
        out.append(f"- {topic['topic']}: {topic['reason']}")
    return "\n".join(out) + "\n"


def column_configs(space: dict, onto: dict, table: str) -> list:
    synonyms = {}
    metrics = {m["id"]: m for m in onto["metrics"]}
    for metric_id, columns in space["metric_columns"].items():
        if table in columns:
            synonyms.setdefault(columns[table], []).extend([metrics[metric_id]["name"], *metrics[metric_id]["synonyms"]])
    if table == onto["metric_view"]["source_table"]:
        for d in onto["metric_view"]["dimensions"]:
            if d.get("synonyms"):
                synonyms.setdefault(d["expr"], []).extend(d["synonyms"])
    matching = set(space["entity_matching"].get(table, []))
    configs = []
    for column in sorted(set(synonyms) | matching):
        config = {"column_name": column}
        if column in synonyms:
            config["synonyms"] = sorted(set(synonyms[column]), key=str.lower)
        if column in matching:
            config["enable_format_assistance"] = True
            config["enable_entity_matching"] = True
        configs.append(config)
    return configs


def serialized_space(space: dict, onto: dict, catalog: str, schema: str) -> dict:
    full = f"{catalog}.{schema}"

    def sql(text: str) -> list:
        return lines(text.replace("{schema}", full))

    tables = [
        {"identifier": f"{full}.{t}", **({"column_configs": cc} if (cc := column_configs(space, onto, t)) else {})}
        for t in space["tables"]
    ]
    joins = [
        {
            "id": hex_id("join", j["left"], j["right"], j["column"]),
            "left": {"identifier": f"{full}.{j['left']}", "alias": j["left"]},
            "right": {"identifier": f"{full}.{j['right']}", "alias": j["right"]},
            "sql": [f"`{j['left']}`.`{j['column']}` = `{j['right']}`.`{j['column']}`",
                    f"--rt=FROM_RELATIONSHIP_TYPE_{j['cardinality']}--"],
        }
        for j in space["joins"]
    ]
    examples = [
        {
            "id": hex_id("example", e["question"]),
            "question": [e["question"]],
            "sql": sql(e["sql"]),
            "usage_guidance": [e["guidance"]],
        }
        for e in space["examples"]
    ]
    benchmarks = [
        {
            "id": hex_id("benchmark", b["id"]),
            "question": [b["question"]],
            "answer": [{"format": "SQL", "content": sql(space["answer_sql"][b["answer"]])}],
        }
        for b in space["benchmarks"]
    ]
    return {
        "version": 2,
        "config": {
            "sample_questions": sorted(
                ({"id": hex_id("sample", q), "question": [q]} for q in space["sample_questions"]), key=lambda x: x["id"]),
        },
        "data_sources": {
            "tables": sorted(tables, key=lambda t: t["identifier"]),
            "metric_views": sorted(({"identifier": f"{full}.{m}"} for m in space["metric_views"]),
                                   key=lambda t: t["identifier"]),
        },
        "instructions": {
            "text_instructions": [{"id": hex_id("text", "main"), "content": lines(instruction_text(space, onto))}],
            "example_question_sqls": sorted(examples, key=lambda x: x["id"]),
            "join_specs": sorted(joins, key=lambda x: x["id"]),
        },
        "benchmarks": {"questions": sorted(benchmarks, key=lambda x: x["id"])},
    }


def render() -> str:
    space = yaml.safe_load(SPACE.read_text())
    onto = yaml.safe_load(ONTOLOGY.read_text())
    body = serialized_space(space, onto, bundle_default("catalog"), bundle_default("schema"))
    return json.dumps(body, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if the committed file is out of date")
    args = parser.parse_args()
    text = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != text:
            print(f"{OUTPUT.relative_to(ROOT)} is out of date: run python3 scripts/build_genie_space.py")
            return 1
        print(f"{OUTPUT.relative_to(ROOT)} is up to date")
        return 0
    OUTPUT.write_text(text)
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
