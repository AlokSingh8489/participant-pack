"""Task 2.5 (CI and local): the document questions of the brief must retrieve their source page.

For every ground-truth answer of type "documents" (D1-D4 in tests/eval/expected_answers.json), ask the AI Search
index the question and require the cited document and page among the top results. Exit 1 if any misses.

    python3 scripts/check_retrieval.py --index ai_workshop.as1063.docs_chunks_index [--top 3]
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = ROOT / "tests" / "eval" / "expected_answers.json"


def expected_sources(answer: dict) -> set:
    """{('DOC-02', 2)} from source strings like 'Trade promotion policy (doc 02) §3.1, p. 2'."""
    out = set()
    for source in answer["sources"]:
        doc = re.search(r"\(doc (\d{2})", source)
        page = re.search(r"p\. (\d+)", source)
        if doc and page:
            out.add((f"DOC-{doc.group(1)}", int(page.group(1))))
    return out


def cases() -> list:
    return [
        (a["id"], a["question"], expected_sources(a))
        for a in json.loads(ANSWERS.read_text())
        if a["type"] == "documents"
    ]


def search(index: str, question: str, top: int) -> list:
    body = {"query_text": question, "columns": ["chunk_id", "doc_id", "page"], "num_results": top}
    result = subprocess.run(
        ["databricks", "api", "post", f"/api/2.0/vector-search/indexes/{index}/query", "--json", json.dumps(body)],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise SystemExit(f"query failed: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    columns = [c["name"] for c in data["manifest"]["columns"]]
    return [dict(zip(columns, row)) for row in data.get("result", {}).get("data_array", [])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--index", required=True)
    parser.add_argument("--top", type=int, default=3)
    args = parser.parse_args()

    misses = []
    for answer_id, question, expected in cases():
        hits = search(args.index, question, args.top)
        found = [(h["doc_id"], int(h["page"])) for h in hits]
        ok = bool(expected & set(found))
        print(f"{answer_id} {'OK  ' if ok else 'MISS'} expected {sorted(expected)} top {args.top}: {found}")
        if not ok:
            misses.append(answer_id)
    if misses:
        print(f"retrieval misses: {misses}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
