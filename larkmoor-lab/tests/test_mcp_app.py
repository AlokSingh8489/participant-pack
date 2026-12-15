"""Task 2.9: the MCP server: exactly two tools with the right schemas over 2.7, bundle wiring, Claude Code config
and the CI check.

Runs without fastmcp: load_tools() is called with a fake server that records what is registered, and the tools run
with a fake transport.
"""

import inspect
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "mcp_app"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(APP))

import check_mcp  # noqa: E402
import vendor_tools  # noqa: E402
from server import tools  # noqa: E402  (src/mcp_app/server/tools.py)

from larkmoor_tools import LarkmoorTools  # noqa: E402  (a vendored copy)

ANSWERS = {a["id"]: a for a in json.loads((ROOT / "tests" / "eval" / "expected_answers.json").read_text())}


def bundle(name: str) -> dict:
    return yaml.safe_load((ROOT / "resources" / name).read_text())["resources"]


class FakeServer:
    def __init__(self):
        self.registered = {}

    def tool(self, name):
        def register(fn):
            self.registered[name] = fn
            return fn
        return register


class Fake:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def do(self, method, path, body=None, query=None):
        self.calls.append((method, path, body))
        return self.responses.pop(0)


SEARCH_RESPONSE = {
    "manifest": {"columns": [{"name": n} for n in ["chunk_id", "doc_id", "doc_title", "page", "section", "text", "score"]]},
    "result": {"data_array": [["DOC-02-p2-c0", "DOC-02", "Trade promotion policy", 2.0, "3. Rules", "Snacks | 25%", 0.99]]},
}
GENIE_DONE = {"status": "COMPLETED", "attachments": [
    {"attachment_id": "a1", "query": {"query": "SELECT 1 FROM `c`.`s`.`gold_revenue_by_period`"}},
    {"text": {"content": "Net revenue was 11,562,551.25 USD."}}]}
GENIE_RESULT = {"statement_response": {"manifest": {"schema": {"columns": [{"name": "net_revenue_usd"}]}, "total_row_count": 1},
                                       "result": {"data_array": [["11562551.25"]]}}}


# --- tools ---------------------------------------------------------------------------------------------------
def test_server_registers_exactly_two_tools_with_client_facing_schemas():
    server = FakeServer()
    tools.load_tools(server)
    assert sorted(server.registered) == ["query_sales", "search_documents"]
    search, sales = server.registered["search_documents"], server.registered["query_sales"]
    assert list(inspect.signature(search).parameters) == ["query", "k", "doc_id"]
    assert list(inspect.signature(sales).parameters) == ["question", "conversation_id"]
    assert inspect.signature(search).parameters["k"].default == 5
    for fn in (search, sales):  # the docstring is what Claude Code reads to choose a tool
        assert "Args:" in fn.__doc__ and "Returns:" in fn.__doc__


def test_tool_docstrings_match_the_ontology():
    doc = FakeServer()
    tools.load_tools(doc)
    onto = yaml.safe_load((ROOT / "ontology" / "larkmoor.yaml").read_text())
    assert f"{len(onto['documents'])} business documents" in doc.registered["search_documents"].__doc__
    assert "calendar year" in onto["fiscal"]["financial_year"]
    assert "calendar year" in doc.registered["query_sales"].__doc__


def test_search_documents_returns_citations_and_clamps_k():
    fake = Fake(SEARCH_RESPONSE)
    out = tools.search_documents("max discount", k=50, doc_id="DOC-02", tools=LarkmoorTools("idx", "space", fake))
    assert out["ok"] and out["chunks"][0]["citation"] == "Trade promotion policy (DOC-02), p. 2"
    body = fake.calls[0][2]
    assert body["num_results"] == tools.MAX_K and json.loads(body["filters_json"]) == {"doc_id": "DOC-02"}
    json.dumps(out)  # an MCP result must be JSON


def test_query_sales_returns_sql_rows_and_conversation_for_follow_ups():
    fake = Fake({"conversation_id": "c1", "message_id": "m1"}, GENIE_DONE, GENIE_RESULT)
    out = tools.query_sales("T1", tools=LarkmoorTools("idx", "space", fake))
    assert out["ok"] and out["rows"] == [["11562551.25"]] and out["tables"] == ["gold_revenue_by_period"]
    assert out["conversation_id"] == "c1"
    follow_up = Fake({"conversation_id": "c1", "message_id": "m2"}, GENIE_DONE, GENIE_RESULT)
    tools.query_sales("and Q3?", conversation_id="c1", tools=LarkmoorTools("idx", "space", follow_up))
    assert "/conversations/c1/messages" in follow_up.calls[0][1]


def test_query_sales_reports_errors_instead_of_raising():
    failed = Fake({"conversation_id": "c", "message_id": "m"}, {"status": "FAILED", "error": {"error": "warehouse stopped"}})
    out = tools.query_sales("T1", tools=LarkmoorTools("idx", "space", failed))
    assert out["ok"] is False and out["error"] == "warehouse stopped"


def test_vendored_package_matches_src_larkmoor_tools():
    assert APP / "larkmoor_tools" in vendor_tools.targets()
    assert not vendor_tools.differs(APP / "larkmoor_tools"), "Re-run: python3 scripts/vendor_tools.py"


# --- app, bundle and Claude Code -----------------------------------------------------------------------------
def test_app_env_comes_from_the_bundle_app_resources():
    app = bundle("mcp_app.yml")["apps"]["mcp_app"]
    names = {r["name"] for r in app["resources"]}
    config = yaml.safe_load((APP / "app.yaml").read_text())
    assert config["command"] == ["uv", "run", "mcp-server"]
    value_from = {e["name"]: e["valueFrom"] for e in config["env"] if "valueFrom" in e}
    assert value_from == {"LARKMOOR_GENIE_SPACE_ID": "genie-space", "LARKMOOR_INDEX": "docs-index"}
    assert set(value_from.values()) <= names and "sql-warehouse" in names
    assert not any("serving_endpoint" in r for r in app["resources"])  # the MCP server calls no LLM
    assert app["name"] == "mcp-${var.schema}" and app["source_code_path"] == "../src/mcp_app"
    assert 'mcp-server = "server.main:main"' in (APP / "pyproject.toml").read_text()


def test_app_service_principal_can_read_gold_and_keeps_its_access_on_redeploy():
    sp = "${resources.apps.mcp_app.service_principal_client_id}"
    assert {"principal": sp, "privileges": ["USE_SCHEMA", "SELECT"]} in bundle("storage.yml")["schemas"]["larkmoor"]["grants"]
    assert {"principal": sp, "privileges": ["SELECT"]} in bundle("search.yml")["vector_search_indexes"]["docs_chunks_index"]["grants"]
    assert {"service_principal_name": sp, "level": "CAN_RUN"} in bundle("genie.yml")["genie_spaces"]["larkmoor_sales"]["permissions"]


def test_claude_code_config_points_at_the_app_and_holds_no_token():
    config = json.loads((ROOT.parent / ".mcp.json").read_text())
    server = config["mcpServers"]["larkmoor-sales"]
    assert server["type"] == "http" and server["url"].startswith("https://mcp-as1063-") and server["url"].endswith("/mcp")
    assert server["headers"] == {"Authorization": "Bearer ${DATABRICKS_MCP_TOKEN}"}  # filled in from the environment


def test_no_secrets_or_ids_in_the_app_source():
    text = "".join(p.read_text() for p in APP.rglob("*") if p.is_file() and p.suffix in {".py", ".yaml", ".toml", ".md"})
    for space_id in ("01f1f258300f154086788c91a56e5fe9", "01f1f8685e551123b4f73eeaf87f2bba"):  # old space (until 2026-12-15) and current
        assert space_id not in text
    assert "dapi" not in text and "access_token\":" not in text
    assert ".env" in (APP / ".gitignore").read_text()


# --- CI check ------------------------------------------------------------------------------------------------
def test_reply_parsing_handles_json_and_event_streams():
    message = {"jsonrpc": "2.0", "id": 2, "result": {"tools": []}}
    assert check_mcp.parse_reply("application/json", json.dumps(message)) == message
    stream = "event: message\ndata: " + json.dumps(message) + "\n\n"
    assert check_mcp.parse_reply("text/event-stream; charset=utf-8", stream) == message
    assert check_mcp.tool_output({"structuredContent": {"a": 1}}) == {"a": 1}
    assert check_mcp.tool_output({"content": [{"type": "text", "text": "{\"a\": 1}"}]}) == {"a": 1}


def test_checks_for_d1_and_t1():
    search = tools.search_documents("q", tools=LarkmoorTools("idx", "space", Fake(SEARCH_RESPONSE)))
    assert check_mcp.check_search(search, ANSWERS["D1"]) == []
    assert check_mcp.check_search({"chunks": []}, ANSWERS["D1"]) == ["DOC-02 not in results", "missing 25%"]
    sales = tools.query_sales("T1", tools=LarkmoorTools("idx", "space", Fake(
        {"conversation_id": "c", "message_id": "m"}, GENIE_DONE, GENIE_RESULT)))
    assert check_mcp.check_sales(sales, ANSWERS["T1"]) == []
    assert check_mcp.check_sales({**sales, "rows": [["11000000"]]}, ANSWERS["T1"]) == ["missing 11562551.25"]


def test_ci_starts_the_mcp_app_after_the_chatbot_then_checks_it():
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    order = ["bundle deploy -t workshop", "check_chat.py --app chat-as1063", "bundle run -t workshop mcp_app",
             "check_mcp.py --app mcp-as1063"]
    positions = [ci.index(step) for step in order]
    assert positions == sorted(positions)


# --- Claude Code launcher and guide --------------------------------------------------------------------------
LAUNCHER = ROOT / "scripts" / "claude_mcp.sh"


def test_launcher_fills_the_variable_mcp_json_reads_and_never_prints_the_token():
    import os
    import subprocess

    script = LAUNCHER.read_text()
    assert os.access(LAUNCHER, os.X_OK)
    assert subprocess.run(["bash", "-n", str(LAUNCHER)]).returncode == 0
    assert "export DATABRICKS_MCP_TOKEN" in script and "databricks auth token" in script
    assert "larkmoor-sales" in script and 'exec claude "$@"' in script
    for line in script.splitlines():
        if line.lstrip().startswith(("echo", "printf")) and "DATABRICKS_MCP_TOKEN" in line:
            raise AssertionError(f"prints the token: {line}")
    header = json.loads((ROOT.parent / ".mcp.json").read_text())["mcpServers"]["larkmoor-sales"]["headers"]
    assert "${DATABRICKS_MCP_TOKEN}" in header["Authorization"]


def test_guide_documents_the_launcher_the_tools_and_the_server_name():
    guide = (ROOT / "docs" / "claude-code-mcp.md").read_text()
    for text in ("scripts/claude_mcp.sh", "query_sales", "search_documents", "larkmoor-sales", "/mcp",
                 "databricks auth login -p larkmoor", "--check"):
        assert text in guide, text
    assert "docs/claude-code-mcp.md" in (APP / "README.md").read_text()
