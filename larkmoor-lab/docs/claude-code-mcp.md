# Calling the Larkmoor tools from Claude Code

Claude Code can use the same two tools as the chatbot through the MCP server `mcp-as1063` (task 2.9):

| Tool | What it does | Use it for |
|---|---|---|
| `query_sales` | Asks the Genie space "Larkmoor sales (as1063)" a question in plain English. Genie writes and runs the SQL on the gold tables. | Revenue, units, promotions and rebate volume by period, region, product or retailer |
| `search_documents` | Searches the 10 business documents (AI Search, hybrid) and returns passages with a citation, e.g. "Trade promotion policy (DOC-02), p. 2". | Rules, limits, terms and procedures |

`query_sales` is the way to use Genie from Claude Code. The Databricks managed Genie MCP server is not enabled in this workspace (plan note N3).

## How it connects

```
Claude Code ──(.mcp.json: URL + Bearer ${DATABRICKS_MCP_TOKEN})──► mcp-as1063 /mcp ──► Genie space, AI Search index
                 token from `databricks auth token -p larkmoor`        runs as the app's service principal
```

- **`.mcp.json`** (repository root, in Git) names the server `larkmoor-sales` and its URL. It holds no token: Claude Code fills in `${DATABRICKS_MCP_TOKEN}` from the environment when it starts.
- **The token** is your own workspace sign-in (OAuth), from the Databricks CLI. It lasts about an hour and is never written to a file.
- **Access:** you need CAN USE on the app `mcp-as1063` (the developer has CAN MANAGE; reviewers get CAN USE in task 3.5). The tools then run as the app's service principal, so everyone sees the same data as the chatbot.

## Before the first time

1. Databricks CLI signed in with the `larkmoor` profile: `databricks auth login -p larkmoor` (task 1.1).
2. Claude Code installed (`claude --version`).
3. The app is running: `databricks apps get mcp-as1063 -p larkmoor` shows `RUNNING`. CI starts it on every deploy.

## Start Claude Code with the tools

From anywhere in the repository:

```bash
larkmoor-lab/scripts/claude_mcp.sh
```

The script:
1. gets a fresh token from the CLI and puts it in `DATABRICKS_MCP_TOKEN` (never printed);
2. lists the server's tools the way Claude Code will, and stops with a clear message if the sign-in, your access or the app is the problem;
3. starts `claude` from the repository root, where `.mcp.json` is.

Other ways to run it:

```bash
larkmoor-lab/scripts/claude_mcp.sh --check          # only check the connection, do not start Claude Code
larkmoor-lab/scripts/claude_mcp.sh -- --continue    # pass arguments to claude after --
DATABRICKS_PROFILE=other larkmoor-lab/scripts/claude_mcp.sh
```

Without the script, the same thing by hand:

```bash
cd ~/Desktop/participant-pack
export DATABRICKS_MCP_TOKEN=$(databricks auth token -p larkmoor | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])")
claude
```

### The first session

1. Claude Code asks whether to use the project MCP server **`larkmoor-sales`** from `.mcp.json`. Approve it. (Until then, `claude mcp list` shows it as "Pending approval".)
2. Type **`/mcp`**. It should show `larkmoor-sales` connected, with the tools `query_sales` and `search_documents`.
3. The first time each tool is called, Claude Code asks for permission. Allow it once, or always for this project.

In Claude Code the tools are named `mcp__larkmoor-sales__query_sales` and `mcp__larkmoor-sales__search_documents`.

## Asking questions

Name the tool when you want to be sure which one runs:

| Ask | Expected |
|---|---|
| "Use query_sales: what was total net revenue in Q2 FY2026?" | 11,562,551.25 USD, from `gold_revenue_by_period`, with Genie's SQL |
| "Use query_sales: which region had the highest net revenue in FY2025, and how much?" | South, 15,697,931.17 USD |
| "Use search_documents: what is the maximum discount on a Snacks promotion?" | 25%, Trade promotion policy (DOC-02), p. 2 |
| "Find the Snacks discount cap with search_documents, then use query_sales to list Q2 FY2026 Snacks promotions above it." | Both tools, documents first: the same pattern as the chatbot's "both" questions |

Tips:
- **Follow-ups:** every `query_sales` answer includes a `conversation_id`. Ask "and for Q3?" and Claude Code can pass it back, so Genie keeps the context.
- **Limits in the question:** Genie only knows the tables. Rules such as discount caps or rebate tiers come from the documents, so look them up with `search_documents` first and write the numbers into the `query_sales` question.
- **Fiscal calendar:** the fiscal year is the calendar year (Q2 FY2026 = April–June 2026); a week counts in the period it starts in.
- **Time:** `query_sales` takes about 15–20 s (Genie), `search_documents` 1–5 s.
- **Rows:** Genie returns at most 50 rows per answer, with `row_count` and `truncated` when there are more.

## When it does not work

| Symptom | Cause | Fix |
|---|---|---|
| `/mcp` shows `larkmoor-sales` failed, or calls return 401 after a while | The token expired (about an hour) | Exit Claude Code and run `larkmoor-lab/scripts/claude_mcp.sh` again |
| The script says "no token for profile larkmoor" | The CLI sign-in expired | `databricks auth login -p larkmoor`, then run the script again |
| The script says "the server refused the token (HTTP 302/401/403)" | No CAN USE on the app, or a stale sign-in | Sign in again; if it persists, ask for CAN USE on `mcp-as1063` |
| The script says "the app is not running (HTTP 502/503/504)" | The app is stopped or redeploying | `databricks apps get mcp-as1063 -p larkmoor`; the next CI deploy starts it |
| `larkmoor-sales` is not listed at all | Claude Code was started outside the repository | Use the script, or start `claude` from `participant-pack/` |
| "Pending approval" | The server was never approved | Start `claude` interactively and approve it |
| A tool answer has `"ok": false` and an `error` | Genie or the search failed (for example a stopped warehouse); the tools report errors instead of failing | Read the `error`; ask again, or check the warehouse |

## Checking the server without Claude Code

```bash
larkmoor-lab/scripts/claude_mcp.sh --check                       # lists the tools with your sign-in
python3 larkmoor-lab/scripts/check_mcp.py --app mcp-as1063       # also calls each tool once (D1, T1); CI runs this
```

## Security

- No token is in Git: `.mcp.json` only references `${DATABRICKS_MCP_TOKEN}`, and a test checks it.
- The token stays in the shell that started Claude Code. Close that terminal to discard it.
- Without a token, the app's URL redirects to the Databricks sign-in page.
- The tools only read: an AI Search query and Genie questions over the gold tables. They cannot change data.

See also: SAD section 3.4 (design), `src/mcp_app/README.md` (the server's code and how to run it locally).
