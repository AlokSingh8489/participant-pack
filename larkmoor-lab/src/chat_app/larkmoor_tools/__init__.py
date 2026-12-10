"""Larkmoor tools: the two abilities the chatbot (task 2.8) and the MCP server (task 2.9) share.

    from larkmoor_tools import LarkmoorTools
    tools = LarkmoorTools.from_env()          # LARKMOOR_INDEX, LARKMOOR_GENIE_SPACE_ID set by the bundle
    tools.search_documents("maximum discount on Snacks")
    tools.ask_genie("net revenue in Q2 FY2026")

Index name and Genie space id come from the environment (or arguments), never from code.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

from .genie import GenieAnswer, ask_genie, find_space_id, tables_in
from .search import Chunk, SearchResult, search_documents
from .transport import RetryingTransport, SdkTransport, ToolError, Transport, default_transport

__all__ = [
    "Chunk", "GenieAnswer", "LarkmoorTools", "RetryingTransport", "SdkTransport", "SearchResult", "ToolError",
    "Transport", "ask_genie", "default_transport", "find_space_id", "search_documents", "tables_in",
]


@dataclass
class LarkmoorTools:
    index: str
    genie_space_id: str
    transport: Transport
    query_type: str = "HYBRID"

    @classmethod
    def from_env(cls, transport: Optional[Transport] = None) -> "LarkmoorTools":
        missing = [v for v in ("LARKMOOR_INDEX", "LARKMOOR_GENIE_SPACE_ID") if not os.environ.get(v)]
        if missing:
            raise ToolError(f"missing environment variables: {', '.join(missing)}")
        return cls(
            index=os.environ["LARKMOOR_INDEX"],
            genie_space_id=os.environ["LARKMOOR_GENIE_SPACE_ID"],
            transport=transport or default_transport(),
            query_type=os.environ.get("LARKMOOR_SEARCH_QUERY_TYPE", "HYBRID"),
        )

    def search_documents(self, query: str, k: int = 5, doc_id: Optional[str] = None) -> SearchResult:
        return search_documents(self.transport, self.index, query, k=k, doc_id=doc_id, query_type=self.query_type)

    def ask_genie(self, question: str, conversation_id: Optional[str] = None, **options) -> GenieAnswer:
        return ask_genie(self.transport, self.genie_space_id, question, conversation_id=conversation_id, **options)
