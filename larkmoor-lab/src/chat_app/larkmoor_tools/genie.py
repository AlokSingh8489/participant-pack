"""ask_genie: ask the Genie space a question and return its answer, the SQL it ran and the rows.

Failures (Genie error, timeout, no query) come back as a GenieAnswer with a status and an error, not as an
exception, so the agent can say what went wrong instead of crashing.
"""

from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass, field
from typing import Callable, List, Optional

from .transport import ToolError, Transport

DONE = {"COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}
# `catalog`.`schema`.`gold_sales_enriched` or catalog.schema.gold_sales_enriched
TABLE = re.compile(r"`?\w+`?\.`?\w+`?\.`?((?:gold|mv|ont)_\w+)`?", re.I)


@dataclass
class GenieAnswer:
    question: str
    status: str  # COMPLETED, FAILED, CANCELLED, TIMEOUT, ERROR, ...
    text: str = ""
    sql: str = ""
    columns: List[str] = field(default_factory=list)
    rows: List[list] = field(default_factory=list)
    row_count: int = 0
    truncated: bool = False
    tables: List[str] = field(default_factory=list)
    conversation_id: Optional[str] = None
    message_id: Optional[str] = None
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.status == "COMPLETED" and self.error is None

    def to_dict(self) -> dict:
        return {**asdict(self), "ok": self.ok}


def tables_in(sql: str) -> List[str]:
    return sorted({m.group(1).lower() for m in TABLE.finditer(sql or "")})


def _start(transport: Transport, space_id: str, question: str, conversation_id: Optional[str]) -> tuple:
    base = f"/api/2.0/genie/spaces/{space_id}"
    if conversation_id:
        message = transport.do("POST", f"{base}/conversations/{conversation_id}/messages", body={"content": question})
        return conversation_id, message.get("message_id") or message["id"]
    started = transport.do("POST", f"{base}/start-conversation", body={"content": question})
    return started["conversation_id"], started["message_id"]


def ask_genie(transport: Transport, space_id: str, question: str, conversation_id: Optional[str] = None,
              timeout_s: float = 120, poll_s: float = 2, max_rows: int = 50,
              sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> GenieAnswer:
    """Ask `question` (in a new conversation, or continuing `conversation_id`) and wait for the answer."""
    answer = GenieAnswer(question=question, status="ERROR")
    try:
        answer.conversation_id, answer.message_id = _start(transport, space_id, question, conversation_id)
        path = f"/api/2.0/genie/spaces/{space_id}/conversations/{answer.conversation_id}/messages/{answer.message_id}"
        deadline = clock() + timeout_s
        while True:
            message = transport.do("GET", path)
            status = message.get("status", "")
            if status in DONE:
                break
            if clock() > deadline:
                answer.status, answer.error = "TIMEOUT", f"no answer after {timeout_s:.0f} s (last status {status})"
                return answer
            sleep(poll_s)
        answer.status = status
        if status != "COMPLETED":
            error = message.get("error") or {}
            answer.error = error.get("error") or error.get("message") or str(error) or status
            return answer
        for attachment in message.get("attachments") or []:
            if attachment.get("text"):
                answer.text = attachment["text"].get("content", "")
            if attachment.get("query"):
                query = attachment["query"]
                answer.sql = query.get("query", "")
                answer.text = answer.text or query.get("description", "")
                result = transport.do("GET", f"{path}/attachments/{attachment['attachment_id']}/query-result")
                _read_result(answer, result.get("statement_response") or {}, max_rows)
        answer.tables = tables_in(answer.sql)
        if not answer.sql and not answer.text:
            answer.error = "Genie returned no answer"
    except ToolError as error:
        answer.status, answer.error = "ERROR", str(error)
    return answer


def _read_result(answer: GenieAnswer, statement: dict, max_rows: int) -> None:
    manifest = statement.get("manifest") or {}
    answer.columns = [c["name"] for c in (manifest.get("schema") or {}).get("columns", [])]
    rows = (statement.get("result") or {}).get("data_array") or []
    answer.row_count = int(manifest.get("total_row_count") or len(rows))
    answer.rows = rows[:max_rows]
    answer.truncated = answer.row_count > len(answer.rows)


def find_space_id(transport: Transport, title: str) -> str:
    """Id of the Genie space with this title, among the spaces the caller can see."""
    token = None
    while True:
        page = transport.do("GET", "/api/2.0/genie/spaces", query={"page_token": token} if token else None)
        for space in page.get("spaces", []):
            if space.get("title") == title:
                return space["space_id"]
        token = page.get("next_page_token")
        if not token:
            raise ToolError(f"no Genie space titled {title!r} visible to this identity")
