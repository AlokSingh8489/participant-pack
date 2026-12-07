"""Task 2.6 (CI and local): ask the Genie space the graded questions, also in alias phrasings, and check the answers.

Questions are the `benchmarks` of src/genie/genie_space.yaml (T1-T4 as written in the brief, plus phrasings with
aliases such as "Northline" and "sea salt chips 150g"). Each answer's numbers (and region) must appear in the result
of the SQL Genie ran, within a cent. Exit 1 if any question fails. In CI it runs as the deploy service principal,
which also proves the Genie API is callable by a service principal.

    python3 scripts/check_genie.py --title "Larkmoor sales (as1063)" [--only T1,T3-alias]
"""

import argparse
import json
import subprocess
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPACE = ROOT / "src" / "genie" / "genie_space.yaml"
ANSWERS = ROOT / "tests" / "eval" / "expected_answers.json"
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


def api(method: str, path: str, body: dict = None, tries: int = 6) -> dict:
    cmd = ["databricks", "api", method, path] + (["--json", json.dumps(body)] if body is not None else [])
    for attempt in range(tries):
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if not result.returncode:
            return json.loads(result.stdout or "{}")
        error = (result.stderr or result.stdout).strip()
        if attempt + 1 < tries and any(s in error for s in ("429", "RESOURCE_EXHAUSTED", "Too many requests", "TEMPORARILY_UNAVAILABLE")):
            time.sleep(15 * (attempt + 1))
            continue
        raise SystemExit(f"{method.upper()} {path} failed: {error[:600]}")


def find_space(title: str) -> str:
    token = None
    while True:
        page = api("get", "/api/2.0/genie/spaces" + (f"?page_token={token}" if token else ""))
        for space in page.get("spaces", []):
            if space.get("title") == title:
                return space["space_id"]
        token = page.get("next_page_token")
        if not token:
            raise SystemExit(f"no Genie space titled {title!r} visible to this identity")


def ask(space_id: str, question: str, timeout_s: int = 300) -> tuple:
    """(sql, rows, text) of Genie's answer."""
    started = api("post", f"/api/2.0/genie/spaces/{space_id}/start-conversation", {"content": question})
    conv, msg = started["conversation_id"], started["message_id"]
    base = f"/api/2.0/genie/spaces/{space_id}/conversations/{conv}/messages/{msg}"
    deadline = time.time() + timeout_s
    while True:
        message = api("get", base)
        if message.get("status") in ("COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"):
            break
        if time.time() > deadline:
            return "", [], f"timed out (status {message.get('status')})"
        time.sleep(4)
    if message["status"] != "COMPLETED":
        return "", [], f"{message['status']}: {json.dumps(message.get('error', ''))[:300]}"
    sql, rows, text = "", [], ""
    for attachment in message.get("attachments") or []:
        if attachment.get("text"):
            text = attachment["text"].get("content", "")
        if attachment.get("query"):
            sql = attachment["query"].get("query", "")
            result = api("get", f"{base}/attachments/{attachment['attachment_id']}/query-result")
            rows = (result.get("statement_response") or {}).get("result", {}).get("data_array") or []
    return sql, rows, text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True)
    parser.add_argument("--only", help="comma-separated benchmark ids")
    args = parser.parse_args()

    expected = {a["id"]: a["answer"] for a in json.loads(ANSWERS.read_text())}
    benchmarks = yaml.safe_load(SPACE.read_text())["benchmarks"]
    if args.only:
        benchmarks = [b for b in benchmarks if b["id"] in args.only.split(",")]
    space_id = find_space(args.title)
    print(f"Genie space {space_id} ({args.title})")

    failures = []
    for b in benchmarks:
        sql, rows, text = ask(space_id, b["question"])
        gaps = missing(expected[b["answer"]], rows)
        status = "OK  " if rows and not gaps else "FAIL"
        print(f"{b['id']:<16} {status} {b['question']}")
        print(f"    result: {rows[:3]}" + (f"  missing: {gaps}" if gaps else ""))
        if status == "FAIL":
            print(f"    sql: {' '.join(sql.split())[:400]}")
            if text:
                print(f"    text: {text[:300]}")
            failures.append(b["id"])
        time.sleep(3)  # stay under the conversation API's per-minute limit
    if failures:
        print(f"Genie check failed: {failures}")
        return 1
    print(f"all {len(benchmarks)} Genie answers match the expected answers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
