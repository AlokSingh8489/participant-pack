"""Task 2.3: static checks on the document parsing SQL (the data checks run in the pipeline: dq_docs_checks)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL = re.sub(r"--[^\n]*", "", (ROOT / "src" / "pipeline" / "docs.sql").read_text())


def test_pipeline_includes_docs():
    assert "../src/pipeline/docs.sql" in (ROOT / "resources" / "pipeline.yml").read_text()


def test_pdfs_are_parsed_once_by_a_streaming_table():
    assert "CREATE OR REFRESH STREAMING TABLE docs_parsed" in SQL
    assert "FROM STREAM read_files('${source_volume_path}/pdfs', format => 'binaryFile', pathGlobFilter => '*.pdf')" in SQL


def test_parser_version_is_pinned():
    assert "ai_parse_document(content, map('version', '2.0'))" in SQL


def test_pdf_bytes_are_not_stored():
    select = SQL.split("FROM files;")[0].rsplit("SELECT", 1)[1]
    assert not re.search(r"(?<!:)\bcontent\b", select), "the binary content column must not be selected"


def test_every_column_has_a_comment():
    block = re.search(r"STREAMING TABLE docs_parsed \((.*?)\n\)\nCOMMENT '", SQL, re.S).group(1)
    for line in block.strip().splitlines():
        assert line.strip().startswith("CONSTRAINT") or " COMMENT '" in line, line


def test_parse_failures_fail_the_update():
    for name in ("parsed_without_error", "has_pages", "has_text"):
        assert f"CONSTRAINT {name} EXPECT" in SQL
    for check in ("P1", "P2", "P3", "P4", "P5"):
        assert f"'{check}'" in SQL
    assert "EXPECT (actual = expected) ON VIOLATION FAIL UPDATE" in SQL
