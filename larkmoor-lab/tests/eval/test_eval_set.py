"""Task 3.1: eval_set.json is up to date, has the planned mix, and its document answers are in the PDFs."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PDFS = ROOT.parent / "data" / "pdfs"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))

import check_chat  # noqa: E402
import compute_eval_set as ev  # noqa: E402

STORED = json.loads((HERE / "eval_set.json").read_text())
BRIEF = {a["id"] for a in json.loads((HERE / "expected_answers.json").read_text())}
ONTOLOGY = yaml.safe_load((ROOT / "ontology" / "larkmoor.yaml").read_text())


def test_eval_set_file_is_up_to_date():
    assert STORED == ev.entries, "Re-run: python3 tests/eval/compute_eval_set.py"


def test_planned_mix_of_questions():
    """Plan 3.1: ~8 documents, ~8 tables, ~8 both, ~5 declines, plus ~8 alias and paraphrase variants."""
    prefixes = [e["id"][:2] for e in STORED]
    assert {p: prefixes.count(p) for p in set(prefixes)} == {"ED": 9, "ET": 8, "EB": 8, "EX": 6, "EA": 8}
    assert len({e["id"] for e in STORED}) == len(STORED)
    assert not {e["id"] for e in STORED} & BRIEF  # new questions, not the brief's examples
    assert len({e["question"] for e in STORED}) == len(STORED)


def test_every_question_is_gradable():
    for e in STORED:
        assert e["facts"], e["id"]
        if e["type"] == "decline":
            assert e["sources"] == [] and e["docs"] == [], e["id"]
            continue
        assert e["sources"], e["id"]
        assert e["docs"] or e["tables"], e["id"]
        # the documents to cite are the ones named in the sources, in the form check_chat.py reads
        assert e["docs"] == check_chat.expected_docs(e), e["id"]


def test_number_facts_are_in_the_answer():
    """A graded number must be one the answer states, so grading cannot drift from the computed answer."""
    for e in STORED:
        answer = json.dumps(e["answer"]) if not isinstance(e["answer"], str) else e["answer"]
        for fact in e["facts"]:
            for option in fact if isinstance(fact, list) else [fact]:
                if re.fullmatch(r"\d+(\.\d+)?", option):
                    assert check_chat.has_fact(answer.replace(",", ""), option), (e["id"], option)


def test_document_answers_carry_a_quote_and_a_page():
    for e in STORED:
        if e["type"] == "documents":
            assert e.get("quote"), e["id"]
            assert all(re.search(r"\(doc \d{2}", s) and "p. " in s for s in e["sources"]), e["id"]


def pdf_text(doc: str) -> str:
    pdf = next(PDFS.glob(f"{doc}-*.pdf"))
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    return " ".join(text.split())


@pytest.mark.skipif(not shutil.which("pdftotext") or not PDFS.is_dir(), reason="needs pdftotext and data/pdfs")
def test_quotes_are_in_the_pdfs():
    """The document answers were read from the PDFs, not from the chunks or the ontology."""
    for e in STORED:
        if not e.get("quote"):
            continue
        doc = e["docs"][0][-2:]
        if doc == "08":  # scanned: no text layer; read from the page image (OCR checked in task 1.2)
            continue
        assert " ".join(e["quote"].split()) in pdf_text(doc), e["id"]


def test_aliases_and_ambiguous_terms_come_from_the_ontology():
    aliases = {a.lower() for group in ONTOLOGY["aliases"].values() for names in group.values() for a in names}
    ambiguous = {t["term"] for t in ONTOLOGY["ambiguous_terms"]}
    by_id = {e["id"]: e for e in STORED}
    assert "Northline" in by_id["EA1"]["question"] and "last quarter" in by_id["EA1"]["question"]
    assert "bbq puffs" in by_id["EA4"]["question"] and "bbq puffs" in aliases
    assert "cold brew" in by_id["EA7"]["question"] and "cold brew" in aliases
    assert "west online store" in aliases and "West online store" in by_id["EA5"]["question"]
    assert {"sea salt chips", "peanut butter"} <= ambiguous
    assert ev.LATEST_QUARTER == ONTOLOGY["fiscal"]["latest_quarter"]


def test_declines_cover_the_out_of_scope_topics():
    topics = {t["topic"] for t in ONTOLOGY["out_of_scope"]}
    covered = {"Competitors and market share", "Forecasts and predictions", "Costs, margins and profit",
               "Periods without data", "Rebates for distributors other than Northline", "Stock, deliveries and invoices"}
    assert covered == topics
    assert sum(e["type"] == "decline" for e in STORED) == len(topics)


def test_document_figures_agree_with_the_data():
    """Doc 05 and doc 06 publish figures the data must reproduce; a mismatch would make one source wrong."""
    by_id = {e["id"]: e for e in STORED}
    assert round(float(by_id["ET1"]["answer"]["net_revenue_usd"])) == 11792494          # doc 05 §1
    assert by_id["ET2"]["answer"]["units"] == 2858160                                    # doc 05 §1
    assert round(float(by_id["EA3"]["answer"]["net_revenue_usd"])) == 4548007            # doc 05 §2
    assert by_id["EA4"]["answer"]["units"] == 86147                                      # doc 05 §5
    assert len(by_id["EB1"]["answer"]) == 5                                              # doc 05 §4
