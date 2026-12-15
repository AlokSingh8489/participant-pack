# ADR-0005: Our own MCP server app, not the Databricks managed MCP servers

| | |
|---|---|
| Status | Accepted (2026-12-14, by the user; the choice was made on 2026-12-10 when task 2.6 closed) |
| Related | [ADR-0001](0001-cross-source-questions.md), [SAD section 3.4](../SAD.md), [project plan](../project-plan.md) tasks 1.1, 2.6, 2.9 and note N3, [Claude Code guide](../claude-code-mcp.md) |

## Context
Two things need MCP:
- **The brief** (PRD FR-11, FR-12): an MCP server deployed as the Databricks App `mcp-<id>` with at least `search_documents` and `query_sales`, called from Claude Code in the demo.
- **Development:** task 1.1 planned to give Claude Code the Databricks **managed MCP servers** (Genie, Vector Search, Unity Catalog functions at `/api/2.0/mcp/...`) to inspect data and test retrieval while building.

On 2026-12-10 every managed MCP call returned `NOT_FOUND: Databricks managed MCP servers are not enabled. Please ensure that Public Preview for this feature is enabled.` Only a workspace admin can turn the preview on.

## Options
1. **Wait for the managed servers**, use them for development, and build `mcp-<id>` separately for the brief.
   - \+ Raw Genie and index access during development with no code.
   - − Blocked on an admin, with no date. Two MCP setups to keep, and the managed servers would still not meet the brief.
2. **Our own app `mcp-<id>` only, used for both.** A FastMCP server from the Databricks `mcp-server-hello-world` template, exposing the same two abilities as the chatbot through the shared `larkmoor_tools` package. Claude Code connects to it with a project `.mcp.json`.
   - \+ Needs no preview. One server meets the brief and serves development.
   - \+ The tools are the chatbot's tools, written and tested once (task 2.7), so what Claude Code sees is what the chatbot uses.
   - − Only the two high-level tools: no ad-hoc SQL through MCP. The Databricks CLI and SQL Statement API cover that during development.
3. **Our own app that proxies to the managed servers.**
   - − Needs the preview anyway, so it is option 1 with more code.

A related choice inside option 2 was a third tool, `run_sql` (read-only, limited to gold tables). It is left out: it would need SQL validation and an allow-list, and Genie already answers table questions with its SQL shown.

## Decision
**Option 2.** `mcp-as1063` exposes exactly `search_documents(query, k, doc_id)` and `query_sales(question, conversation_id)`. It runs as its own service principal with the chatbot's data grants except the Claude endpoint, because the MCP server calls no LLM. `run_sql` is not built.

## Consequences
- **Authentication:** Claude Code sends a workspace OAuth token from `databricks auth token -p larkmoor`. `.mcp.json` reads it from the environment variable `DATABRICKS_MCP_TOKEN`, so no token is in Git. The token is short-lived, so `scripts/claude_mcp.sh` fetches it, checks the server and starts Claude Code.
- **The client does the reasoning.** The server has no prompt, so the chatbot's rules (documents first, thresholds written into the Genie question, cite every fact) are not enforced for MCP callers. The tool descriptions and the server instructions carry the essentials, and every result includes a ready `citation`.
- **Checked on every deploy:** `scripts/check_mcp.py` speaks MCP over HTTP, checks that exactly the two tools are listed, and calls D1 and T1.
- **If an admin enables the preview later,** the managed servers can be added to `.mcp.json` for development only (note N3). Nothing in the product depends on them.
