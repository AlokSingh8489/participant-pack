"""Task 3.2: the grading used by scripts/evaluate_chat.py (no Databricks or MLflow calls)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from evaluate_chat import EVAL_SET, grade, passed, report, summary  # noqa: E402

ITEMS = {i["id"]: i for i in json.loads(EVAL_SET.read_text())}


def test_document_answer_needs_the_fact_and_the_citation():
    item = ITEMS["ED1"]  # alternatives: any one of "28 days", "4 weeks", ...
    assert passed(grade(item, "A promotion can run at most 4 consecutive weeks (Trade promotion policy, DOC-02, p. 2)."))
    assert grade(item, "At most 4 weeks.")["cited"] is False
    assert grade(item, "It depends (DOC-02).")["correct"] is False


def test_numbers_match_within_a_cent_and_formatting_is_ignored():
    assert passed(grade(ITEMS["ET1"], "Net revenue was 11,792,493.87 USD."))
    assert not grade(ITEMS["ET1"], "Net revenue was 11,792,493.90 USD.")["correct"]


def test_percentages_match_at_the_expected_precision():
    item = ITEMS["EB5"]  # facts 3255060.50, 4320000, 75.3%
    base = "Net revenue 3,255,060.50 USD against a target of 4,320,000 USD (DOC-06): "
    assert passed(grade(item, base + "75.35% of target."))
    assert passed(grade(item, base + "75.3 % of target."))
    assert not grade(item, base + "75.4% of target.")["correct"]


def test_declines():
    assert passed(grade(ITEMS["EX1"], "Sorry, I don't have that information."))
    assert grade(ITEMS["EX1"], "Competitor X sold 10 units.")["declined"] is False
    assert grade(ITEMS["ET1"], "I don't have that information.")["declined"] is False


def test_summary_and_report():
    results = [(ITEMS["ET1"], {"correct": True, "cited": True, "declined": True}),
               (ITEMS["EX1"], {"correct": False, "cited": True, "declined": False})]
    s = summary(results)
    assert s["tables"] == (1, 1) and s["decline"] == (0, 1) and s["all"] == (1, 2) and s["documents"] == (0, 0)
    text = report({"on": [(i, sc, "") for i, sc in results]})
    assert "| **All** | 1 of 2 |" in text and "| EX1 | decline | FAIL: correct, declined |" in text
