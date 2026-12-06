"""Task 2.2c: turn ontology/larkmoor.yaml into tables (ADR-0004, SAD section 3.1a).

The functions that build rows are plain Python, so tests/test_ontology.py runs them without Spark.
In the pipeline, each table below is a materialized view over those rows. The pipeline configuration
value `ontology_path` points at the YAML in the bundle's workspace files.

Entities that exist in the data (products, stores, ...) are NOT built here: src/pipeline/ontology.sql
generates them from bronze and gold and combines them with the ont_yaml_* tables below.
"""

import re

try:  # Lakeflow Declarative Pipelines
    from pyspark import pipelines as dp

    materialized_view = dp.materialized_view
except ImportError:  # older runtimes, or local tests (no Spark)
    try:
        import dlt

        materialized_view = dlt.table
    except ImportError:
        materialized_view = None

ALL = "ALL"


def _text(value) -> str:
    return "" if value is None else str(value)


def document_rows(onto: dict) -> list:
    return [
        (d["id"], d["title"], d["file"], d["pages"], _text(d.get("owner")), bool(d.get("scanned", False)), d["about"])
        for d in onto["documents"]
    ]


def entity_rows(onto: dict) -> list:
    """Entities defined only in the YAML: documents, policy rules and references, metrics."""
    rows = []
    for d in onto["documents"]:
        rows.append(("Document", d["id"], d["title"], d["about"]))
    for r in onto["rule_references"]:
        rows.append(("PolicyRule", r["id"], r["rule"], f"{r['kind']}; see {r['document']} section {r['section']} p.{r['page']}"))
    for m in onto["metrics"]:
        rows.append(("Metric", m["id"], m["name"], m["definition"]))
    return rows


def synonym_rows(onto: dict) -> list:
    """(alias, entity_type, entity_id, source, note) for curated aliases, ambiguous terms and metric synonyms."""
    rows = []
    for entity_type, by_id in onto["aliases"].items():
        for entity_id, aliases in by_id.items():
            for alias in aliases:
                rows.append((str(alias), entity_type, str(entity_id), "yaml_alias", ""))
    for t in onto["ambiguous_terms"]:
        for entity_id in t["ids"]:
            rows.append((t["term"], t["type"], entity_id, "yaml_ambiguous", t["guidance"]))
    for m in onto["metrics"]:
        for alias in m["synonyms"]:
            rows.append((alias, "Metric", m["id"], "yaml_metric", ""))
    return rows


def relationship_rows(onto: dict) -> list:
    """(subject_type, subject_id, predicate, object_type, object_id) defined in the YAML."""
    rows = []
    for r in onto["rule_references"]:
        rows.append(("PolicyRule", r["id"], "defined_in", "Document", r["document"]))
        for target in r["applies_to"]["ids"]:
            rows.append(("PolicyRule", r["id"], "applies_to", r["applies_to"]["type"], str(target)))
    for m in onto["metrics"]:
        if m.get("document"):
            rows.append(("Metric", m["id"], "defined_in", "Document", m["document"]))
    return rows


def metric_rows(onto: dict) -> list:
    return [
        (m["id"], m["name"], m["definition"], m["unit"], m["source_table"], m["expression"],
         ", ".join(m["synonyms"]), _text(m.get("document")), _text(m.get("section")), _text(m.get("page")))
        for m in onto["metrics"]
    ]


def rule_reference_rows(onto: dict) -> list:
    docs = {d["id"]: d for d in onto["documents"]}
    rows = []
    for r in onto["rule_references"]:
        doc = docs.get(r["document"], {})
        rows.append((
            r["id"], r["kind"], r["rule"], r["applies_to"]["type"], ", ".join(str(i) for i in r["applies_to"]["ids"]),
            r["document"], _text(doc.get("title")), _text(doc.get("file")), doc.get("pages"),
            _text(r["section"]), _text(r["page"]), r["search_hint"], r["compare_with"],
        ))
    return rows


def out_of_scope_rows(onto: dict) -> list:
    return [(o["topic"], o["reason"], " | ".join(o["examples"])) for o in onto["out_of_scope"]]


def fiscal_rows(onto: dict) -> list:
    return [(key, str(value)) for key, value in onto["fiscal"].items()]


# Table name -> (comment, schema, row builder). Column comments are written for Genie and the agent.
TABLES = {
    "ont_documents": (
        "Ontology: the 10 documents in the library, with title, file and page count. Use the title when citing.",
        "doc_id STRING COMMENT 'Document code, e.g. DOC-02.', "
        "title STRING COMMENT 'Document title, e.g. Trade promotion policy.', "
        "file_name STRING COMMENT 'PDF file name in the raw volume, e.g. 02-trade-promotion-policy.pdf.', "
        "pages INT COMMENT 'Number of pages in the PDF.', "
        "owner STRING COMMENT 'Team that owns the document.', "
        "scanned BOOLEAN COMMENT 'True for scanned documents whose text comes from OCR (doc 08).', "
        "about STRING COMMENT 'What the document covers.'",
        document_rows,
    ),
    "ont_yaml_entities": (
        "Ontology input: entities defined only in larkmoor.yaml (documents, policy rules, metrics). Combined into ont_entities.",
        "entity_type STRING, entity_id STRING, name STRING, description STRING",
        entity_rows,
    ),
    "ont_yaml_synonyms": (
        "Ontology input: curated aliases, ambiguous terms and metric synonyms from larkmoor.yaml. Combined into ont_synonyms.",
        "alias STRING, entity_type STRING, entity_id STRING, source STRING, note STRING",
        synonym_rows,
    ),
    "ont_yaml_relationships": (
        "Ontology input: relationships defined in larkmoor.yaml (rule -> document, rule -> what it applies to). Combined into ont_relationships.",
        "subject_type STRING, subject_id STRING, predicate STRING, object_type STRING, object_id STRING",
        relationship_rows,
    ),
    "ont_metrics": (
        "Ontology: metric definitions. Use these meanings: revenue and sales mean net revenue unless gross is asked for.",
        "metric_id STRING COMMENT 'Metric code, e.g. net_revenue.', "
        "name STRING COMMENT 'Metric name.', "
        "definition STRING COMMENT 'What the metric means in Larkmoor terms.', "
        "unit STRING COMMENT 'USD, packs, ratio or USD per pack.', "
        "source_table STRING COMMENT 'Gold table the metric is computed from.', "
        "expression STRING COMMENT 'SQL aggregate over source_table.', "
        "synonyms STRING COMMENT 'Words people use for this metric, comma-separated.', "
        "document_id STRING COMMENT 'Document that defines the metric, if any, e.g. DOC-04.', "
        "section STRING COMMENT 'Section of that document.', "
        "page STRING COMMENT 'Page of that document.'",
        metric_rows,
    ),
    "ont_rule_references": (
        "Ontology: where each policy rule, target or reference fact is written. Pointers only: the value (limit, ceiling, tier, "
        "target) is never stored; retrieve it from the document page and cite it.",
        "rule_id STRING COMMENT 'Rule code, e.g. RULE-PROMO-MAX-DISCOUNT.', "
        "kind STRING COMMENT 'policy_rule, definition, target or reference.', "
        "rule STRING COMMENT 'What the rule is about, without its value.', "
        "applies_to_type STRING COMMENT 'Entity type the rule applies to, e.g. Category or Distributor.', "
        "applies_to_ids STRING COMMENT 'Entity ids it applies to, or ALL.', "
        "document_id STRING COMMENT 'Document that holds the rule, e.g. DOC-02.', "
        "document_title STRING COMMENT 'Title of that document.', "
        "document_file STRING COMMENT 'PDF file name.', "
        "document_pages INT COMMENT 'Number of pages in the document.', "
        "section STRING COMMENT 'Section number(s) of the rule; empty if the document has none.', "
        "page STRING COMMENT 'Page or page range of the rule, e.g. 2 or 1-3.', "
        "search_hint STRING COMMENT 'Words to search the document index with.', "
        "compare_with STRING COMMENT 'Gold table and column the rule is checked against, or none when the data cannot show it.'",
        rule_reference_rows,
    ),
    "ont_out_of_scope": (
        "Ontology: topics the assistant must decline or answer only in part, with the reason.",
        "topic STRING COMMENT 'Kind of question.', "
        "reason STRING COMMENT 'Why it cannot be answered from the tables and documents.', "
        "examples STRING COMMENT 'Example questions, separated by |.'",
        out_of_scope_rows,
    ),
    "ont_fiscal_calendar_rules": (
        "Ontology: fiscal calendar rules and the period the data covers.",
        "rule_key STRING COMMENT 'e.g. week_rule, data_last_week, latest_quarter.', rule_text STRING COMMENT 'The rule or value.'",
        fiscal_rows,
    ),
}


def data_schema(schema: str) -> str:
    """The schema without column comments, for createDataFrame."""
    return re.sub(r" COMMENT '[^']*'", "", schema)


def _define_tables() -> None:
    import yaml
    from pyspark.sql import SparkSession

    spark = SparkSession.getActiveSession()
    with open(spark.conf.get("ontology_path")) as f:
        onto = yaml.safe_load(f)

    for name, (comment, schema, build) in TABLES.items():
        rows = build(onto)

        def table(rows=rows, schema=data_schema(schema)):
            return SparkSession.getActiveSession().createDataFrame(rows, schema)

        materialized_view(name=name, comment=comment, schema=schema)(table)


if materialized_view is not None:
    _define_tables()
