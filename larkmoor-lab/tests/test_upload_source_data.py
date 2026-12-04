"""Unit tests for the upload verification logic (no Databricks calls)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from upload_source_data import compare, local_files, remote_files  # noqa: E402


def test_compare_all_present():
    assert compare({"a.csv": 10, "b.pdf": 20}, {"a.csv": 10, "b.pdf": 20, "extra": 1}) == []


def test_compare_missing_and_size_mismatch():
    problems = compare({"a.csv": 10, "b.pdf": 20}, {"a.csv": 11})
    assert problems == ["missing in volume: b.pdf", "size mismatch: a.csv local=10 volume=11"]


def test_remote_files_ignores_directories():
    listing = [
        {"name": "sales.csv", "is_directory": False, "size": 5},
        {"name": "sub", "is_directory": True, "size": 0},
    ]
    assert remote_files(listing) == {"sales.csv": 5}


def test_local_files_ignores_hidden(tmp_path):
    (tmp_path / "x.csv").write_text("abc")
    (tmp_path / ".DS_Store").write_text("junk")
    assert local_files(tmp_path) == {"x.csv": 3}
