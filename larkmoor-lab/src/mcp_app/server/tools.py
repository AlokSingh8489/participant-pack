"""The MCP server's two tools (task 2.9), over the shared larkmoor_tools package (task 2.7).

Replaces the template's example tools. The plain functions below take an optional LarkmoorTools so the tests can
pass one with a fake transport; load_tools() registers thin wrappers without that parameter, so the MCP schema
only shows what a client should send. Both tools run as the app's service principal (resources/mcp_app.yml) and
return the package's to_dict(): errors come back as a status and an `error` field, never as an exception.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from larkmoor_tools import LarkmoorTools

MAX_K = 10


@lru_cache(maxsize=1)
def default_tools() -> LarkmoorTools:
    """Index and Genie space from the app's environment (app.yaml); the app's service principal."""
    return LarkmoorTools.from_env()


def search_documents(query: str, k: int = 5, doc_id: Optional[str] = None,
                     tools: Optional[LarkmoorTools] = None) -> dict:
    tools = tools or default_tools()
    return tools.search_documents(query, k=max(1, min(int(k), MAX_K)), doc_id=doc_id or None).to_dict()


def query_sales(question: str, conversation_id: Optional[str] = None, tools: Optional[LarkmoorTools] = None) -> dict:
    tools = tools or default_tools()
    return tools.ask_genie(question, conversation_id=conversation_id or None).to_dict()


def load_tools(mcp_server):
    """Register the two tools. Their docstrings are what an MCP client (Claude Code) reads to choose a tool."""

    @mcp_server.tool(name="search_documents")
    def search_documents_tool(query: str, k: int = 5, doc_id: Optional[str] = None) -> dict:
        """Search Larkmoor Foods' 10 business documents (DOC-01 to DOC-10: strategy, trade promotion policy,
        pricing, the Northline distribution agreement, quarterly review, snacks category plan, product
        specifications, returns and recall, consumer research, packaging) and return the most relevant passages.

        Use it for rules, limits, terms and procedures: discount caps, rebate tiers, shelf life, recall times.

        Args:
            query: What to look for, in plain words, e.g. "maximum discount on a Snacks promotion".
            k: Number of passages to return (1-10, default 5).
            doc_id: Optional document to search within, e.g. "DOC-02" (trade promotion policy).

        Returns:
            chunks: passages with doc_id, doc_title, page, section, text, score and `citation`
            ("Trade promotion policy (DOC-02), p. 2"); `error` is set if the search failed.
        """
        return search_documents(query, k=k, doc_id=doc_id)

    @mcp_server.tool(name="query_sales")
    def query_sales_tool(question: str, conversation_id: Optional[str] = None) -> dict:
        """Ask a question in plain English about Larkmoor's sales data (net revenue, units, promotions,
        distributor rebate volume, by fiscal period, region, product, retailer). Genie writes and runs the SQL
        on the gold tables.

        Write any limits into the question, e.g. "promotions starting in Q2 FY2026 with discount_pct above 25".
        The fiscal year is the calendar year (Q2 FY2026 = April-June 2026); a week counts in the period it starts in.

        Args:
            question: The question, e.g. "What was total net revenue in Q2 FY2026?".
            conversation_id: Optional id from an earlier answer, to ask a follow-up in the same conversation.

        Returns:
            Genie's text answer, the `sql` it ran, the `tables` used, `columns` and `rows` (first 50, with
            `row_count` and `truncated`), `status`, and `conversation_id` for follow-ups; `error` on failure.
        """
        return query_sales(question, conversation_id=conversation_id)

    return search_documents_tool, query_sales_tool
