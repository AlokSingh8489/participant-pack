"""Task 2.0: expected_answers.json must always equal what compute_ground_truth.py produces."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import compute_ground_truth as gt  # noqa: E402


def test_expected_answers_file_is_up_to_date():
    stored = json.loads((HERE / "expected_answers.json").read_text())
    assert stored == gt.answers, "Re-run: python3 tests/eval/compute_ground_truth.py"


def test_all_example_questions_covered():
    ids = {a["id"] for a in gt.answers}
    assert ids == {"D1", "D2", "D3", "D4", "T1", "T2", "T3", "T4", "B1", "B2", "B3", "B4", "X1"}


def test_every_answer_names_a_source_except_declines():
    for a in gt.answers:
        assert a["sources"] or a["type"] == "decline", a["id"]
