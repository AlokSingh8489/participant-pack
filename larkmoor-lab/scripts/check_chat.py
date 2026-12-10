"""Task 2.8 (CI and local): ask the chatbot the brief's 12 example questions and the decline case through /responses.

For each question in tests/eval/expected_answers.json the answer must contain the expected facts (numbers within a
cent, so "11,562,551.25 USD" matches 11562551.25), cite the expected document (its doc id, e.g. DOC-02), and for
X1 decline. Latency is printed against the PRD targets (20 s single-source, 45 s multi-source). Exit 1 if any fails.

    python3 scripts/check_chat.py --url http://localhost:8000          # a local `uv run start-server`
    python3 scripts/check_chat.py --app chat-as1063                    # the deployed app (Databricks SDK auth)
    python3 scripts/check_chat.py --app chat-as1063 --only T1,B4
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = ROOT / "tests" / "eval" / "expected_answers.json"
DECLINE = "don't have that information"
TARGET_S = {"documents": 20, "tables": 20, "both": 45, "decline": 20}

# Facts the answer must state, for the questions whose expected answer is not a table row (tables use CHECK_KEYS).
FACTS = {
    "D1": ["25%"],
    "D2": ["210 days"],
    "D3": ["4 hours"],
    "D4": ["Taste", "71%"],
    "B1": ["PR-2026-022", "PR-2026-028"],
    "B2": ["1207292.82"],
    "B3": ["LM-BK-10", "LM-BV-09", "LM-SN-04", "LM-SS-08"],
    "B4": ["2393649.38", "47872.99"],
}
CHECK_KEYS = ("region", "net_revenue_usd", "units", "qualifying_volume_usd")


def required_facts(answer: dict) -> list:
    if answer["id"] in FACTS:
        return FACTS[answer["id"]]
    rows = answer["answer"] if isinstance(answer["answer"], list) else [answer["answer"]]
    if answer["type"] == "tables":
        return [str(row[k]) for row in rows for k in CHECK_KEYS if k in row]
    return []


def expected_docs(answer: dict) -> list:
    """['DOC-02'] from sources like 'Trade promotion policy (doc 02) §3.1, p. 2'."""
    return sorted({f"DOC-{m}" for s in answer["sources"] for m in re.findall(r"\(doc (\d{2})", s)})


def numbers_in(text: str) -> list:
    out = []
    for token in re.findall(r"\d[\d,]*(?:\.\d+)?", text):
        try:
            out.append(Decimal(token.replace(",", "")))
        except InvalidOperation:
            pass
    return out


def has_fact(text: str, fact: str) -> bool:
    try:
        want = Decimal(fact)
    except InvalidOperation:
        return fact.lower() in text.lower()
    return any(abs(n - want) <= Decimal("0.01") for n in numbers_in(text))


def grade(answer: dict, text: str) -> list:
    """Problems with one reply (empty = pass)."""
    if answer["type"] == "decline":
        return [] if DECLINE in text.lower().replace("’", "'") else ["did not decline"]
    problems = [f"missing {f}" for f in required_facts(answer) if not has_fact(text, f)]
    problems += [f"no citation of {d}" for d in expected_docs(answer) if d not in text]
    return problems


def reply_text(response: dict) -> tuple:
    """(final text, tool calls) from a Responses API response."""
    texts, tools = [], []
    for item in response.get("output", []):
        if item.get("type") == "message":
            texts += [c.get("text", "") for c in item.get("content", []) if c.get("type") == "output_text"]
        elif item.get("type") == "function_call":
            tools.append(item.get("name"))
    return "\n".join(texts), tools


def post(url: str, body: dict, headers: dict, timeout: int = 300) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def app_endpoint(app_name: str) -> tuple:
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    app = w.apps.get(app_name)
    if not app.url:
        raise SystemExit(f"app {app_name} has no URL yet (state {app.app_status})")
    return app.url.rstrip("/"), w.config.authenticate()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--url", help="base URL of a local agent server")
    where.add_argument("--app", help="name of the deployed Databricks App")
    parser.add_argument("--only", help="comma-separated question ids")
    parser.add_argument("--show", action="store_true", help="print every reply")
    args = parser.parse_args()

    base, headers = (args.url.rstrip("/"), {}) if args.url else app_endpoint(args.app)
    answers = json.loads(ANSWERS.read_text())
    if args.only:
        answers = [a for a in answers if a["id"] in args.only.split(",")]
    print(f"asking {len(answers)} questions at {base}/responses")

    failures = []
    for a in answers:
        started = time.time()
        try:
            text, tools = reply_text(post(f"{base}/responses", {"input": [{"role": "user", "content": a["question"]}]}, headers))
            problems = grade(a, text)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            text, tools, problems = "", [], [f"request failed: {error}"]
        seconds = time.time() - started
        slow = " (over target)" if seconds > TARGET_S[a["type"]] else ""
        print(f"{a['id']:<3} {'OK  ' if not problems else 'FAIL'} {seconds:5.1f}s{slow} tools={tools} {'; '.join(problems)}")
        if problems or args.show:
            print("    " + " ".join(text.split())[:700])
        if problems:
            failures.append(a["id"])
    if failures:
        print(f"chatbot check failed: {failures}")
        return 1
    print(f"all {len(answers)} answers correct, cited and declined as expected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
