#!/usr/bin/env bash
# Start Claude Code connected to the Larkmoor MCP server mcp-as1063 (task 2.9). Guide: docs/claude-code-mcp.md
#
# Gets a fresh workspace OAuth token from the Databricks CLI, puts it in DATABRICKS_MCP_TOKEN (which the repo's
# .mcp.json reads), checks that the server answers, then starts `claude` from the repository root. The token is
# never printed or written to a file, and lasts about an hour: run this script again when it expires.
#
#   larkmoor-lab/scripts/claude_mcp.sh                    # check, then start Claude Code
#   larkmoor-lab/scripts/claude_mcp.sh --check            # only check the connection
#   larkmoor-lab/scripts/claude_mcp.sh -- --continue      # pass arguments to claude after --
#   DATABRICKS_PROFILE=other larkmoor-lab/scripts/claude_mcp.sh   # another CLI profile (default: larkmoor)

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PROFILE="${DATABRICKS_PROFILE:-larkmoor}"
SERVER="larkmoor-sales"
CHECK_ONLY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) CHECK_ONLY=1; shift ;;
    --) shift; break ;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) break ;;
  esac
done

fail() { echo "claude_mcp: $*" >&2; exit 1; }

for tool in databricks python3 curl; do
  command -v "$tool" >/dev/null || fail "$tool is not installed"
done
[[ $CHECK_ONLY -eq 1 ]] || command -v claude >/dev/null || fail "claude (Claude Code) is not installed"
[[ -f "$REPO_ROOT/.mcp.json" ]] || fail "no .mcp.json in $REPO_ROOT"

URL="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["mcpServers"][sys.argv[2]]["url"])' \
  "$REPO_ROOT/.mcp.json" "$SERVER")" || fail ".mcp.json has no server $SERVER"

# 1. Token from the CLI login (U2M OAuth). Fails if the login has expired.
if ! TOKEN_JSON="$(databricks auth token -p "$PROFILE" 2>/dev/null)"; then
  fail "no token for profile $PROFILE. Sign in again: databricks auth login -p $PROFILE"
fi
DATABRICKS_MCP_TOKEN="$(printf '%s' "$TOKEN_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["access_token"])')"
unset TOKEN_JSON
[[ -n "$DATABRICKS_MCP_TOKEN" ]] || fail "the CLI returned an empty token"
export DATABRICKS_MCP_TOKEN

# 2. Check the server: list its tools the way Claude Code will (MCP over HTTP with the bearer token).
REPLY="$(curl -sS --max-time 60 -w '\n%{http_code}' "$URL" \
  -H "Authorization: Bearer $DATABRICKS_MCP_TOKEN" \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}')" || fail "could not reach $URL"
STATUS="${REPLY##*$'\n'}"
case "$STATUS" in
  200) ;;
  302|401|403) fail "the server refused the token (HTTP $STATUS). Check you have CAN USE on the app, or sign in again: databricks auth login -p $PROFILE" ;;
  502|503|504) fail "the app is not running (HTTP $STATUS). Check: databricks apps get mcp-as1063 -p $PROFILE" ;;
  *) fail "unexpected HTTP $STATUS from $URL" ;;
esac
TOOLS="$(printf '%s' "${REPLY%$'\n'*}" | grep -o '"name":"[a-z_]*"' | cut -d'"' -f4 | sort -u | paste -sd ' ' -)"
echo "MCP server $SERVER at $URL: tools ${TOOLS:-none listed}"
echo "Token valid for about an hour; run this script again when calls start failing."

[[ $CHECK_ONLY -eq 1 ]] && exit 0

# 3. Start Claude Code from the repository root, where it reads .mcp.json.
cd "$REPO_ROOT"
exec claude "$@"
