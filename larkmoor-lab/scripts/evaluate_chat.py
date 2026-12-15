"""Task 3.2: score the deployed chatbot on the 39-question evaluation set with MLflow, with and without the ontology.

Each question in tests/eval/eval_set.json is sent to chat-<id>/responses, once as is and once with custom_inputs
{"ontology": false} (the app then drops the prompt's ontology section and the document filter, agent.py). Three
code scorers grade each reply, using the same matching as scripts/check_chat.py:

  correct   every fact in "facts" is in the reply (numbers within a cent; a list means any one alternative)
  cited     every document in "docs" is cited by its id (DOC-xx)
  declined  a "decline" question is declined, any other is not

`mlflow.genai.evaluate` logs one run per mode to an MLflow experiment in the caller's workspace folder
(larkmoor-eval); the app writes the trace of every answer to its own experiment, tagged larkmoor.ontology.
The per-question results go to docs/evaluation-results.md. Read-only on the data; run locally, never by CI.

    DATABRICKS_CONFIG_PROFILE=larkmoor ~/.venvs/eval/bin/python scripts/evaluate_chat.py --app chat-as1063
    ... --only ED1,ET1 --modes on       # a quick subset
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_chat import DECLINE, app_endpoint, has_fact, post, reply_text  # noqa: E402

EVAL_SET = ROOT / "tests" / "eval" / "eval_set.json"
REPORT = ROOT / "docs" / "evaluation-results.md"
MODES = {"on": True, "off": False}
TYPES = ("documents", "tables", "both", "decline")


# --- grading (pure, unit-tested) -----------------------------------------------------------------------------
def percent_present(text: str, fact: str) -> bool:
    """'75.3%' matches 75.3% or 75.35%: any percentage in the reply that rounds to the expected precision."""
    want = Decimal(fact.rstrip("%"))
    half = Decimal(1).scaleb(want.as_tuple().exponent) / 2
    return any(abs(Decimal(m) - want) <= half for m in re.findall(r"(\d+(?:\.\d+)?)\s?%", text))


def fact_present(text: str, fact) -> bool:
    if isinstance(fact, list):
        return any(fact_present(text, alt) for alt in fact)
    if re.fullmatch(r"\d+(?:\.\d+)?%", fact):
        return percent_present(text, fact)
    return has_fact(text, fact)


def declined(text: str) -> bool:
    return DECLINE in text.lower().replace("’", "'") or "do not have that information" in text.lower()


def grade(item: dict, text: str) -> dict:
    """{scorer: bool} for one reply."""
    is_decline = item["type"] == "decline"
    return {
        "correct": declined(text) if is_decline else all(fact_present(text, f) for f in item["facts"]),
        "cited": all(d in text for d in item["docs"]),
        "declined": declined(text) == is_decline,
    }


def passed(scores: dict) -> bool:
    return all(scores.values())


def summary(results: list) -> dict:
    """{type or 'all': (passed, total)} from [(item, scores)]."""
    out = {}
    for key in (*TYPES, "all"):
        rows = [s for i, s in results if key in ("all", i["type"])]
        out[key] = (sum(passed(s) for s in rows), len(rows))
    return out


# --- running ---------------------------------------------------------------------------------------------------
def ask(base: str, headers: dict, question: str, ontology: bool) -> str:
    body = {"input": [{"role": "user", "content": question}]}
    if not ontology:
        body["custom_inputs"] = {"ontology": False}
    for attempt in range(2):
        try:
            text, _ = reply_text(post(f"{base}/responses", body, headers))
            return text
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            if attempt:
                return f"[request failed: {error}]"
            time.sleep(5)
    return ""


def run_mode(mode: str, items: list, base: str, headers: dict) -> list:
    import mlflow
    from mlflow.genai.scorers import scorer

    by_question = {i["question"]: i for i in items}
    replies = {}

    def predict_fn(question: str) -> str:
        replies[question] = ask(base, headers, question, MODES[mode])
        return replies[question]

    def make(name):
        @scorer(name=name)
        def score(inputs, outputs, expectations):
            return grade(by_question[inputs["question"]], outputs or "")[name]
        return score

    data = [{"inputs": {"question": i["question"]}, "expectations": {"id": i["id"], "type": i["type"]}} for i in items]
    with mlflow.start_run(run_name=f"eval-{len(items)}q-ontology-{mode}"):
        mlflow.log_params({"ontology": mode, "questions": len(items), "eval_set": EVAL_SET.name})
        mlflow.genai.evaluate(data=data, predict_fn=predict_fn, scorers=[make(n) for n in ("correct", "cited", "declined")])
        results = [(i, grade(i, replies.get(i["question"], ""))) for i in items]
        for key, (ok, total) in summary(results).items():
            if total:
                mlflow.log_metric(f"pass_rate_{key}", ok / total)
    return [(i, s, replies.get(i["question"], "")) for i, s in results]


def report(runs: dict) -> str:
    modes = list(runs)
    lines = [f"# Evaluation results (task 3.2), {date.today().isoformat()}", "",
             "Generated by `scripts/evaluate_chat.py` against the deployed `chat-as1063`. A question passes when the",
             "reply has every expected fact, cites every expected document and declines only when it should.", "",
             "| Type | " + " | ".join(f"ontology {m}" for m in modes) + " |", "|---|" + "---|" * len(modes)]
    sums = {m: summary([(i, s) for i, s, _ in runs[m]]) for m in modes}
    for key in (*TYPES, "all"):
        cells = [f"{sums[m][key][0]} of {sums[m][key][1]}" for m in modes]
        lines.append(f"| {'**All**' if key == 'all' else key} | " + " | ".join(cells) + " |")
    lines += ["", "| Id | Type | " + " | ".join(f"ontology {m}" for m in modes) + " |", "|---|---|" + "---|" * len(modes)]
    for n, (item, _, _) in enumerate(runs[modes[0]]):
        cells = []
        for m in modes:
            s = runs[m][n][1]
            cells.append("pass" if passed(s) else "FAIL: " + ", ".join(k for k, v in s.items() if not v))
        lines.append(f"| {item['id']} | {item['type']} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--app", required=True, help="name of the deployed chatbot app, e.g. chat-as1063")
    parser.add_argument("--modes", default="on,off", help="on, off or on,off (ontology)")
    parser.add_argument("--only", help="comma-separated question ids")
    parser.add_argument("--no-report", action="store_true", help="do not rewrite docs/evaluation-results.md")
    args = parser.parse_args()

    os.environ.setdefault("MLFLOW_GENAI_EVAL_SKIP_TRACE_VALIDATION", "True")  # no extra warm-up call
    import mlflow
    from databricks.sdk import WorkspaceClient

    items = json.loads(EVAL_SET.read_text())
    if args.only:
        items = [i for i in items if i["id"] in args.only.split(",")]
    base, headers = app_endpoint(args.app)
    me = WorkspaceClient().current_user.me().user_name
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(f"/Users/{me}/larkmoor-eval")

    runs = {}
    for mode in args.modes.split(","):
        print(f"ontology {mode}: asking {len(items)} questions", flush=True)
        runs[mode] = run_mode(mode, items, base, headers)
        for item, scores, text in runs[mode]:
            if not passed(scores):
                print(f"  {item['id']} FAIL {[k for k, v in scores.items() if not v]}: {' '.join(text.split())[:300]}")
        ok, total = summary([(i, s) for i, s, _ in runs[mode]])["all"]
        print(f"ontology {mode}: {ok} of {total} passed", flush=True)
    if not args.no_report and not args.only:
        REPORT.write_text(report(runs))
        print(f"wrote {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
