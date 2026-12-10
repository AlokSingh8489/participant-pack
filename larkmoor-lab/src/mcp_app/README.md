# mcp-as1063: Larkmoor sales MCP server (task 2.9)

An MCP server with two tools over the shared `larkmoor_tools` package (task 2.7):

| Tool | What it does |
|---|---|
| `search_documents(query, k=5, doc_id=None)` | AI Search over the document chunks. Returns passages with a `citation` such as "Trade promotion policy (DOC-02), p. 2". |
| `query_sales(question, conversation_id=None)` | Asks the Genie space about the gold sales tables. Returns Genie's answer, the SQL it ran, the tables, the rows (first 50) and a `conversation_id` for follow-ups. |

The server speaks streamable HTTP at `/mcp`. It runs as a Databricks App (`resources/mcp_app.yml`) under the app's own
service principal, which the bundle grants access to the index, the Genie space, the warehouse and the gold tables.
Callers sign in with workspace OAuth, like any Databricks App.

## Origin

Copied from the Databricks app template `mcp-server-hello-world`
(https://github.com/databricks/app-templates, commit 2497548), licensed under the Databricks License.

- Kept unchanged: `server/app_diagnostics.py`, `server/main.py`, `server/security.py`, `server/utils.py`, `static/`.
- Changed: `server/app.py` (server name and instructions), `server/tools.py` (the two tools replace the examples),
  `app.yaml`, `pyproject.toml`.
- Not copied: the template's dev scripts and integration tests. `scripts/check_mcp.py` and `tests/test_mcp_app.py` in
  the bundle replace them.
- `larkmoor_tools/` is a copy of `src/larkmoor_tools/larkmoor_tools`. Refresh it with `python3 scripts/vendor_tools.py`.

## Connect from Claude Code

The repository's `.mcp.json` points Claude Code at `https://<app url>/mcp`. The token comes from an environment
variable and is never stored in Git:

```bash
export DATABRICKS_MCP_TOKEN=$(databricks auth token -p larkmoor | jq -r .access_token)
claude   # from the repository root; approve the "larkmoor-sales" server, then /mcp to check it
```

The token lasts about an hour. Export a new one and restart Claude Code when it expires.

## Run locally

```bash
cd larkmoor-lab/src/mcp_app
cat > .env <<'EOF'   # gitignored
DATABRICKS_CONFIG_PROFILE=larkmoor
LARKMOOR_INDEX=ai_workshop.<schema>.docs_chunks_index
LARKMOOR_GENIE_SPACE_ID=<space id>
EOF
set -a; . ./.env; set +a; uv run mcp-server --port 8000
python3 ../../scripts/check_mcp.py --url http://localhost:8000
```
