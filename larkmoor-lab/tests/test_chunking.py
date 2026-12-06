"""Task 2.4: chunking and entity tagging (src/docs/chunking.py), and the job that runs them."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "docs"))

import chunking  # noqa: E402

TABLE = "<table><tr><th>Category</th><th>Maximum discount</th></tr><tr><td>Snacks</td><td>25%</td></tr></table>"


def el(page, text, kind="text"):
    return {"page": page, "type": kind, "text": text}


def test_tables_become_readable_rows():
    assert chunking.table_to_text(TABLE) == "Category | Maximum discount\nSnacks | 25%"
    assert chunking.table_to_text("<table><tr><td>A &amp; B</td><td> x </td></tr></table>") == "A & B | x"


def test_parser_output_drops_page_furniture_and_numbers_pages_from_1():
    parsed = {"document": {"elements": [
        {"type": "page_header", "content": "LARKMOOR FOODS", "bbox": [{"page_id": 0}]},
        {"type": "section_header", "content": "3.1 Maximum discount", "bbox": [{"page_id": 1}]},
        {"type": "table", "content": TABLE, "bbox": [{"page_id": 1}]},
        {"type": "page_footer", "content": "Larkmoor Foods | Internal Page 2 of 2", "bbox": [{"page_id": 1}]},
        {"type": "text", "content": "   ", "bbox": [{"page_id": 1}]},
    ]}}
    assert chunking.elements_from_parsed(parsed) == [
        el(2, "3.1 Maximum discount", "section_header"),
        el(2, "Category | Maximum discount\nSnacks | 25%", "table"),
    ]


def test_one_small_page_is_one_chunk_with_a_citation_header():
    chunks = chunking.chunk_document("DOC-02", "Trade promotion policy", [el(2, "3.1 Maximum discount", "section_header"), el(2, "No promotion may exceed it.")])
    assert len(chunks) == 1
    c = chunks[0]
    assert c["chunk_id"] == "DOC-02-p2-c0" and c["page"] == 2 and c["section"] == "3.1 Maximum discount"
    assert c["text"].startswith("Trade promotion policy (DOC-02), page 2\n\n3.1 Maximum discount")


def test_chunks_never_cross_a_page():
    elements = [el(1, "a " * 400), el(2, "b " * 400), el(2, "c " * 400)]
    chunks = chunking.chunk_document("DOC-99", "T", elements, max_chars=1000, overlap=100)
    for c in chunks:
        assert {"a": 1, "b": 2, "c": 2}[c["content"].strip()[-1]] == c["page"]
    assert [c["page"] for c in chunks] == sorted(c["page"] for c in chunks)


def test_long_page_splits_between_elements_with_overlap_and_section():
    elements = [el(1, "Rules", "section_header")] + [el(1, f"Paragraph {i} " + "word " * 120) for i in range(6)]
    chunks = chunking.chunk_document("DOC-99", "T", elements, max_chars=1500, overlap=200)
    assert len(chunks) > 1
    assert all(c["char_count"] <= 1500 + 200 for c in chunks)
    paragraphs = [{int(p.split()[0]) for p in c["content"].split("Paragraph ")[1:]} for c in chunks]
    assert set().union(*paragraphs) == set(range(6))  # nothing lost
    for prev, nxt, prev_p, next_p in zip(chunks, chunks[1:], paragraphs, paragraphs[1:]):
        assert min(next_p) > max(prev_p)  # each chunk moves on to new paragraphs
        assert prev["content"][-50:].strip()[-20:] in nxt["content"]  # overlap carried
        assert nxt["section"] == "Rules" and "Section: Rules" in nxt["text"]
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)


def test_tables_stay_whole_even_when_long():
    big = "<table>" + "".join(f"<tr><td>LM-SN-{i:02d}</td><td>{'x' * 60}</td></tr>" for i in range(60)) + "</table>"
    elements = [el(1, "Intro " * 50), el(1, chunking.table_to_text(big), "table")]
    chunks = chunking.chunk_document("DOC-07", "Catalog", elements, max_chars=1000, overlap=100)
    tables = [c for c in chunks if c["has_table"]]
    assert len(tables) == 1 and "LM-SN-00" in tables[0]["content"] and "LM-SN-59" in tables[0]["content"]


def test_a_single_long_paragraph_is_cut_at_words_with_overlap():
    words = " ".join(f"w{i}" for i in range(1500))
    chunks = chunking.chunk_document("DOC-99", "T", [el(1, words)], max_chars=1000, overlap=100)
    assert len(chunks) >= 7
    assert all(c["char_count"] <= 1000 + 2 + 100 for c in chunks)
    assert all(not c["content"].startswith(" ") for c in chunks)
    joined = " ".join(c["content"] for c in chunks)
    assert all(f"w{i}" in joined.split() for i in (0, 750, 1499))


def test_no_chunk_is_only_carried_overlap():
    elements = [el(1, "x " * 450), el(1, "y " * 450)]
    chunks = chunking.chunk_document("DOC-99", "T", elements, max_chars=1000, overlap=100)
    assert chunks[-1]["content"].strip().endswith("y")
    assert all(c["content"].strip() for c in chunks)


SYNONYMS = [
    {"alias_norm": "lm-sn-06", "entity_type": "Product", "entity_id": "LM-SN-06", "sources": "auto"},
    {"alias_norm": "puffwick butter popcorn", "entity_type": "Product", "entity_id": "LM-SN-06", "sources": "auto"},
    {"alias_norm": "northline", "entity_type": "Distributor", "entity_id": "D01", "sources": "yaml_alias"},
    {"alias_norm": "sauces & spreads", "entity_type": "Category", "entity_id": "Sauces & Spreads", "sources": "auto"},
    {"alias_norm": "revenue", "entity_type": "Metric", "entity_id": "net_revenue", "sources": "yaml_metric"},
    {"alias_norm": "last quarter", "entity_type": "FiscalQuarter", "entity_id": "Q3 FY2026", "sources": "yaml_alias"},
    {"alias_norm": "q3 fy2026", "entity_type": "FiscalQuarter", "entity_id": "Q3 FY2026", "sources": "auto"},
    {"alias_norm": "peanut butter", "entity_type": "Product", "entity_id": "LM-SS-04", "sources": "yaml_ambiguous"},
    {"alias_norm": "peanut butter", "entity_type": "Product", "entity_id": "LM-SS-05", "sources": "yaml_ambiguous"},
    {"alias_norm": "creamy peanut butter", "entity_type": "Product", "entity_id": "LM-SS-04", "sources": "yaml_alias"},
]


def test_alias_index_leaves_out_metrics_and_relative_time_words():
    index = chunking.alias_index(SYNONYMS)
    types = {(t, i) for _, t, i in index}
    assert ("Metric", "net_revenue") not in types
    assert " last quarter " not in {a for a, _, _ in index}
    assert (" q3 fy2026 ", "FiscalQuarter", "Q3 FY2026") in index


def test_tagging_matches_whole_words_and_adds_product_categories():
    index = chunking.alias_index(SYNONYMS)
    tags = chunking.tag("LM-SN-06 | Puffwick Butter Popcorn | 90 g. Northline delivers. Sauces & Spreads.", index, {"LM-SN-06": "Snacks"})
    assert tags["skus"] == ["LM-SN-06"]
    assert tags["categories"] == ["Sauces & Spreads", "Snacks"]
    assert "Distributor:D01" in tags["entity_ids"]
    assert chunking.tag("LM-SN-060 northlines", index, {})["entity_ids"] == []


def test_checks_pass_and_fail_as_expected():
    docs = [{"doc_id": "DOC-07", "pages": 1, "scanned": False}, {"doc_id": "DOC-08", "pages": 1, "scanned": True}]
    good = [
        {"chunk_id": "DOC-07-p1-c0", "doc_id": "DOC-07", "page": 1, "char_count": 10, "has_table": True, "skus": ["LM-SN-06"]},
        {"chunk_id": "DOC-08-p1-c0", "doc_id": "DOC-08", "page": 1, "char_count": 10, "has_table": False, "skus": []},
    ]
    rules = [("R1", "DOC-07", "1"), ("R2", "DOC-08", "1")]
    assert all(exp == act for _, _, exp, act in chunking.checks(good, docs, rules, ["LM-SN-06"]))
    bad = [dict(good[0], page=2)]
    failed = {cid for cid, _, exp, act in chunking.checks(bad, docs, rules, ["LM-SN-06", "LM-SN-07"]) if exp != act}
    assert failed == {"C1", "C2", "C3", "C4", "C5"}


def test_job_merges_into_a_change_feed_table_and_runs_after_the_pipeline():
    job_code = (ROOT / "src" / "docs" / "build_chunks.py").read_text()
    assert "delta.enableChangeDataFeed = true" in job_code
    assert "WHEN NOT MATCHED BY SOURCE THEN DELETE" in job_code
    assert "chunking.checks(" in job_code and "raise SystemExit" in job_code
    job = (ROOT / "resources" / "docs_chunks.yml").read_text()
    assert "python_file: ../src/docs/build_chunks.py" in job and "sql_task" not in job
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    assert ci.index("bundle run -t workshop larkmoor_pipeline") < ci.index("bundle run -t workshop docs_chunks_job")


def test_ambiguous_question_terms_do_not_tag_documents():
    """Found after the 2.4 deploy: "peanut butter" inside "Peanut Butter Granola Bars" tagged LM-SS-04/05."""
    index = chunking.alias_index(SYNONYMS)
    assert chunking.tag("LM-BK-05 | Morrowgrain Peanut Butter Granola Bars", index, {})["skus"] == []
    assert chunking.tag("Larkmoor Kitchen Creamy Peanut Butter", index, {})["skus"] == ["LM-SS-04"]
