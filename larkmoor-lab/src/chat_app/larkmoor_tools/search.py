"""search_documents: ask the AI Search index for the chunks that answer a question, ready to cite."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import List, Optional

from .transport import ToolError, Transport

COLUMNS = ["chunk_id", "doc_id", "doc_title", "page", "section", "text"]
QUERY_TYPES = ("HYBRID", "ANN")


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    doc_title: str
    page: int
    section: Optional[str]
    text: str
    score: float

    @property
    def citation(self) -> str:
        """'Trade promotion policy (DOC-02), p. 2': the form the chatbot cites."""
        return f"{self.doc_title} ({self.doc_id}), p. {self.page}"

    def to_dict(self) -> dict:
        return {**asdict(self), "citation": self.citation}


@dataclass
class SearchResult:
    query: str
    chunks: List[Chunk] = field(default_factory=list)
    error: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict:
        return {"query": self.query, "ok": self.ok, "error": self.error, "chunks": [c.to_dict() for c in self.chunks]}


def query_body(query: str, k: int, doc_id: Optional[str], query_type: str) -> dict:
    if query_type not in QUERY_TYPES:
        raise ValueError(f"query_type must be one of {QUERY_TYPES}")
    body = {"query_text": query, "columns": COLUMNS, "num_results": k, "query_type": query_type}
    if doc_id:
        body["filters_json"] = json.dumps({"doc_id": doc_id})
    return body


def parse_response(query: str, response: dict) -> SearchResult:
    """Rows come back as lists in the order of manifest.columns, with the score as the last column."""
    names = [c["name"] for c in (response.get("manifest") or {}).get("columns", [])]
    chunks = []
    for row in (response.get("result") or {}).get("data_array") or []:
        values = dict(zip(names, row))
        chunks.append(Chunk(
            chunk_id=values["chunk_id"],
            doc_id=values["doc_id"],
            doc_title=values["doc_title"],
            page=int(values["page"]),
            section=values.get("section"),
            text=values["text"],
            score=float(values.get("score", row[-1])),
        ))
    return SearchResult(query=query, chunks=chunks)


def search_documents(transport: Transport, index: str, query: str, k: int = 5, doc_id: Optional[str] = None,
                     query_type: str = "HYBRID") -> SearchResult:
    """Top-k chunks for `query`, optionally limited to one document (e.g. 'DOC-07').

    HYBRID (vector + keyword) is the default: on D1-D4 it ranks like ANN, and keywords help exact codes such as SKUs.
    """
    if not query.strip():
        return SearchResult(query=query, error="empty query")
    try:
        response = transport.do("POST", f"/api/2.0/vector-search/indexes/{index}/query",
                                body=query_body(query, k, doc_id, query_type))
    except ToolError as error:
        return SearchResult(query=query, error=str(error))
    return parse_response(query, response)
