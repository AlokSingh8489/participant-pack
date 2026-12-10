"""Task 2.6 (CI and local): ask the Genie space the graded questions, also in alias phrasings, and check the answers.

Questions are the `benchmarks` of src/genie/genie_space.yaml (T1-T4 as written in the brief, plus phrasings with
aliases such as "Northline" and "sea salt chips 150g"). Each answer's numbers (and region) must appear in the result
of the SQL Genie ran, within a cent. Genie is called through larkmoor_tools (task 2.7). Exit 1 if any question
fails. In CI it runs as the deploy service principal, which also proves the Genie API is callable by a service
principal.

    python3 scripts/check_genie.py --title "Larkmoor sales (as1063)" [--only T1,T3-alias]
"""

import argparse
import json
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "src" / "genie" / "genie_space.yaml"
ANSWERS = ROOT / "tests" / "eval" / "expected_answers.json"
sys.path.insert(0, str(ROOT / "src" / "larkmoor_tools"))  # task 2.7: the same package the apps use
CHECK_KEYS = ("region", "net_revenue_usd", "units", "qualifying_volume_usd")  # what a correct answer must show
CENT = Decimal("0.01")


def required_values(answer) -> list:
    """Values the result must contain, from an expected answer (a dict, or a list of dicts for top-N)."""
    rows = answer if isinstance(answer, list) else [answer]
    return [str(row[k]) for row in rows for k in CHECK_KEYS if k in row]


def _number(value):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def contains(cells: list, expected: str) -> bool:
    """True if some cell equals the expected value: numbers within a cent, text ignoring case."""
    want = _number(expected)
    for cell in cells:
        if cell is None:
            continue
        if want is not None:
            got = _number(cell)
            if got is not None and abs(got - want) <= CENT:
                return True
        elif str(cell).strip().lower() == expected.lower():
            return True
    return False


def missing(answer, rows: list) -> list:
    cells = [c for row in rows for c in row]
    return [v for v in required_values(answer) if not contains(cells, v)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--only", help="comma-separated benchmark ids")
    args = parser.parse_args()

    expected = {a["id"]: a["answer"] for a in json.loads(ANSWERS.read_text())}
    benchmarks = yaml.safe_load(SPACE.read_text())["benchmarks"]
    if args.only:
        benchmarks = [b for b in benchmarks if b["id"] in args.only.split(",")]
    import larkmoor_tools

    transport = larkmoor_tools.default_transport()
    space_id = larkmoor_tools.find_space_id(transport, args.title)
    print(f"Genie space {space_id} ({args.title})")

    failures = []
    for b in benchmarks:
        answer = larkmoor_tools.ask_genie(transport, space_id, b["question"], timeout_s=300)
        gaps = missing(expected[b["answer"]], answer.rows)
        status = "OK  " if answer.ok and answer.rows and not gaps else "FAIL"
        print(f"{b['id']:<16} {status} {b['question']}")
        print(f"    result: {answer.rows[:3]}" + (f"  missing: {gaps}" if gaps else ""))
        if status == "FAIL":
            print(f"    status: {answer.status} {answer.error or ''}")
            print(f"    sql: {' '.join(answer.sql.split())[:400]}")
            if answer.text:
                print(f"    text: {answer.text[:300]}")
            failures.append(b["id"])
        time.sleep(3)  # stay under the conversation API's per-minute limit
    if failures:
        print(f"Genie check failed: {failures}")
        return 1
    print(f"all {len(benchmarks)} Genie answers match the expected answers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
