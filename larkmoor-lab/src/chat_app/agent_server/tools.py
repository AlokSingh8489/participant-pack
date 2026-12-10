"""The chatbot's two tools, as plain functions over larkmoor_tools (task 2.7). agent.py wraps them for the agent.

Kept free of the agent SDK and MLflow so tests/test_chat_app.py can run them with a fake transport. Each returns
a compact JSON string, which is what the model reads.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from larkmoor_tools import GenieAnswer, LarkmoorTools, SearchResult

PROMPT_FILE = Path(__file__).with_name("system_prompt.md")
MAX_K = 8


def system_prompt() -> str:
    return PROMPT_FILE.read_text()


@lru_cache(maxsize=1)
def default_tools() -> LarkmoorTools:
    """Index and Genie space from the app's environment (resources/chat_app.yml); the app's service principal."""
    return LarkmoorTools.from_env()


def search_result_json(result: SearchResult) -> str:
    if not result.ok:
        return json.dumps({"query": result.query, "error": result.error})
    return json.dumps({
        "query": result.query,
        "results": [
            {"cite_as": c.citation, "doc_id": c.doc_id, "page": c.page, "section": c.section, "text": c.text}
            for c in result.chunks
        ],
    }, ensure_ascii=False)


def genie_answer_json(answer: GenieAnswer) -> str:
    out = {"question": answer.question, "status": answer.status}
    if answer.error:
        out["error"] = answer.error
    if answer.text:
        out["genie_answer"] = answer.text
    if answer.sql:
        out.update({
            "tables": answer.tables,
            "sql": answer.sql,
            "columns": answer.columns,
            "rows": answer.rows,
            "row_count": answer.row_count,
        })
        if answer.truncated:
            out["note"] = f"only the first {len(answer.rows)} of {answer.row_count} rows are shown"
    return json.dumps(out, ensure_ascii=False)


def search_documents(query: str, doc_id: Optional[str] = None, k: int = 5, tools: Optional[LarkmoorTools] = None) -> str:
    tools = tools or default_tools()
    return search_result_json(tools.search_documents(query, k=max(1, min(int(k), MAX_K)), doc_id=doc_id or None))


def ask_genie(question: str, tools: Optional[LarkmoorTools] = None) -> str:
    tools = tools or default_tools()
    return genie_answer_json(tools.ask_genie(question))
