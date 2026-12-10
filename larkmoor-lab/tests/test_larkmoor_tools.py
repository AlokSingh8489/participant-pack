"""Task 2.7: the shared tools package, tested with a fake transport (no network, no SDK needed).

Response shapes below are copied from live calls to the index and the Genie space (2026-12-10).
"""

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "larkmoor_tools"))

import larkmoor_tools as lt  # noqa: E402
from larkmoor_tools import search, transport  # noqa: E402

INDEX = "ai_workshop.as1063.docs_chunks_index"
SPACE = "01f1f258300f154086788c91a56e5fe9"

SEARCH_RESPONSE = {
    "manifest": {"column_count": 7, "columns": [{"name": n} for n in search.COLUMNS + ["score"]]},
    "result": {"row_count": 2, "data_array": [
        ["DOC-02-p2-c0", "DOC-02", "Trade promotion policy", 2.0, "3. Rules", "Trade promotion policy (DOC-02), page 2 ...", 0.992],
        ["DOC-06-p1-c0", "DOC-06", "Snacks category plan 2026", 1.0, None, "Snacks category plan 2026 (DOC-06), page 1 ...", 0.984],
    ]},
}
SQL = ("SELECT `fiscal_quarter`, ROUND(SUM(`net_revenue_usd`), 2) AS `net_revenue_usd`\n"
       "FROM `ai_workshop`.`as1063`.`gold_revenue_by_period`\nWHERE `fiscal_quarter` = 'Q2 FY2026'\nGROUP BY `fiscal_quarter`")
MESSAGE_DONE = {
    "id": "m1", "status": "COMPLETED", "attachments": [
        {"attachment_id": "a1", "query": {"query": SQL, "description": "Total net revenue for Q2 FY2026"}},
        {"attachment_id": "a2", "text": {"content": "Larkmoor's total net revenue in **Q2 FY2026** was **11,562,551.25 USD**."}},
    ],
}
QUERY_RESULT = {"statement_response": {
    "manifest": {"schema": {"columns": [{"name": "fiscal_quarter"}, {"name": "net_revenue_usd"}]}, "total_row_count": 1},
    "result": {"data_array": [["Q2 FY2026", "11562551.25"]]},
}}


class FakeTransport:
    """Answers (method, path-suffix) from a script of responses; an Exception in the script is raised."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def do(self, method, path, body=None, query=None):
        self.calls.append((method, path, body, query))
        expected_method, suffix, response = self.script.pop(0)
        assert method == expected_method and path.endswith(suffix), (method, path)
        if isinstance(response, Exception):
            raise response
        return response


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def genie_script(*poll_states, final=MESSAGE_DONE, result=QUERY_RESULT):
    script = [("POST", "/start-conversation", {"conversation_id": "c1", "message_id": "m1"})]
    script += [("GET", "/messages/m1", {"status": s}) for s in poll_states]
    script += [("GET", "/messages/m1", final)]
    if result is not None:
        script += [("GET", "/attachments/a1/query-result", result)]
    return script


# --- search_documents -------------------------------------------------------------------------------------------
def test_search_returns_chunks_with_citations_in_rank_order():
    fake = FakeTransport([("POST", f"/indexes/{INDEX}/query", SEARCH_RESPONSE)])
    result = lt.search_documents(fake, INDEX, "maximum discount on Snacks", k=2)
    assert result.ok and [c.chunk_id for c in result.chunks] == ["DOC-02-p2-c0", "DOC-06-p1-c0"]
    first = result.chunks[0]
    assert first.page == 2 and isinstance(first.page, int) and first.score == 0.992
    assert first.citation == "Trade promotion policy (DOC-02), p. 2"
    assert result.to_dict()["chunks"][1]["section"] is None
    body = fake.calls[0][2]
    assert body["num_results"] == 2 and body["query_type"] == "HYBRID" and "filters_json" not in body
    assert body["columns"] == ["chunk_id", "doc_id", "doc_title", "page", "section", "text"]


def test_search_can_be_limited_to_one_document_and_use_ann():
    fake = FakeTransport([("POST", "/query", {"manifest": {"columns": []}, "result": {}})])
    result = lt.search_documents(fake, INDEX, "peanuts", doc_id="DOC-07", query_type="ANN")
    assert result.ok and result.chunks == []
    body = fake.calls[0][2]
    assert json.loads(body["filters_json"]) == {"doc_id": "DOC-07"} and body["query_type"] == "ANN"
    with pytest.raises(ValueError):
        search.query_body("x", 5, None, "KEYWORD")


def test_search_failures_and_empty_queries_come_back_as_errors():
    fake = FakeTransport([("POST", "/query", transport.ToolError("POST ...: index not found"))])
    result = lt.search_documents(fake, INDEX, "anything")
    assert not result.ok and "index not found" in result.error and result.chunks == []
    assert lt.search_documents(FakeTransport([]), INDEX, "   ").error == "empty query"


# --- ask_genie --------------------------------------------------------------------------------------------------
def test_genie_polls_until_completed_and_returns_text_sql_rows_and_tables():
    clock = Clock()
    fake = FakeTransport(genie_script("SUBMITTED", "EXECUTING_QUERY"))
    answer = lt.ask_genie(fake, SPACE, "What was total net revenue in Q2 FY2026?", sleep=clock.sleep, clock=clock)
    assert answer.ok and answer.status == "COMPLETED"
    assert answer.rows == [["Q2 FY2026", "11562551.25"]] and answer.columns == ["fiscal_quarter", "net_revenue_usd"]
    assert answer.sql == SQL and answer.tables == ["gold_revenue_by_period"]
    assert "11,562,551.25" in answer.text and answer.row_count == 1 and not answer.truncated
    assert (answer.conversation_id, answer.message_id) == ("c1", "m1")
    assert fake.calls[0][2] == {"content": "What was total net revenue in Q2 FY2026?"}
    assert clock.now == 4  # two polls of 2 s


def test_genie_follow_up_continues_the_conversation():
    script = [("POST", "/conversations/c1/messages", {"id": "m2", "conversation_id": "c1"}),
              ("GET", "/conversations/c1/messages/m2", dict(MESSAGE_DONE, attachments=[{"text": {"content": "Q1 was lower."}}]))]
    answer = lt.ask_genie(FakeTransport(script), SPACE, "And in Q1?", conversation_id="c1")
    assert answer.ok and answer.message_id == "m2" and answer.text == "Q1 was lower." and answer.sql == ""


def test_genie_caps_rows_and_says_so():
    rows = [[f"LM-SN-{i:02d}", str(i)] for i in range(39)]
    result = {"statement_response": {"manifest": {"schema": {"columns": [{"name": "sku"}, {"name": "x"}]},
                                                  "total_row_count": 39}, "result": {"data_array": rows}}}
    answer = lt.ask_genie(FakeTransport(genie_script(result=result)), SPACE, "by product", max_rows=5)
    assert answer.row_count == 39 and len(answer.rows) == 5 and answer.truncated


def test_genie_failure_and_timeout_are_statuses_not_exceptions():
    failed = {"status": "FAILED", "error": {"error": "Warehouse is not available", "type": "SQL_EXECUTION_EXCEPTION"}}
    answer = lt.ask_genie(FakeTransport(genie_script(final=failed, result=None)), SPACE, "q")
    assert not answer.ok and answer.status == "FAILED" and answer.error == "Warehouse is not available"

    clock = Clock()
    stuck = [("POST", "/start-conversation", {"conversation_id": "c1", "message_id": "m1"})]
    stuck += [("GET", "/messages/m1", {"status": "EXECUTING_QUERY"})] * 7
    answer = lt.ask_genie(FakeTransport(stuck), SPACE, "q", timeout_s=10, poll_s=2, sleep=clock.sleep, clock=clock)
    assert answer.status == "TIMEOUT" and "EXECUTING_QUERY" in answer.error

    broken = FakeTransport([("POST", "/start-conversation", transport.ToolError("POST ...: PERMISSION_DENIED"))])
    answer = lt.ask_genie(broken, SPACE, "q")
    assert answer.status == "ERROR" and "PERMISSION_DENIED" in answer.error


def test_genie_answer_without_query_or_text_is_an_error():
    empty = dict(MESSAGE_DONE, attachments=[])
    answer = lt.ask_genie(FakeTransport(genie_script(final=empty, result=None)), SPACE, "q")
    assert answer.status == "COMPLETED" and not answer.ok and answer.error == "Genie returned no answer"


def test_tables_are_read_from_genie_sql_with_or_without_backticks():
    sql = ("SELECT * FROM `ai_workshop`.`as1063`.`gold_sales_enriched` s JOIN ai_workshop.as1063.gold_products p "
           "ON s.sku = p.sku, ai_workshop.as1063.mv_sales_metrics")
    assert lt.tables_in(sql) == ["gold_products", "gold_sales_enriched", "mv_sales_metrics"]
    assert lt.tables_in("") == []


def test_find_space_id_follows_pages():
    fake = FakeTransport([
        ("GET", "/genie/spaces", {"spaces": [{"space_id": "x", "title": "Other"}], "next_page_token": "p2"}),
        ("GET", "/genie/spaces", {"spaces": [{"space_id": SPACE, "title": "Larkmoor sales (as1063)"}]}),
    ])
    assert lt.find_space_id(fake, "Larkmoor sales (as1063)") == SPACE
    assert fake.calls[1][3] == {"page_token": "p2"}
    with pytest.raises(lt.ToolError):
        lt.find_space_id(FakeTransport([("GET", "/genie/spaces", {})]), "Missing")


# --- transport and configuration --------------------------------------------------------------------------------
class RateLimited(Exception):
    error_code = "RESOURCE_EXHAUSTED"


def test_retrying_transport_waits_on_rate_limits_and_wraps_other_errors():
    waits = []
    inner = FakeTransport([("GET", "/x", RateLimited("slow down")), ("GET", "/x", RateLimited("429")), ("GET", "/x", {"ok": 1})])
    assert transport.RetryingTransport(inner, wait_s=5, sleep=waits.append).do("GET", "/x") == {"ok": 1}
    assert waits == [5, 10]

    inner = FakeTransport([("GET", "/x", PermissionError("PERMISSION_DENIED"))])
    with pytest.raises(lt.ToolError, match="PERMISSION_DENIED"):
        transport.RetryingTransport(inner, sleep=waits.append).do("GET", "/x")

    inner = FakeTransport([("GET", "/x", RateLimited("429"))] * 3)
    with pytest.raises(lt.ToolError):
        transport.RetryingTransport(inner, tries=3, sleep=lambda s: None).do("GET", "/x")


def test_sdk_transport_passes_calls_to_the_sdk_api_client():
    class Api:
        def do(self, method, path, body=None, query=None):
            return {"method": method, "path": path, "body": body, "query": query}

    class Client:
        api_client = Api()

    assert transport.SdkTransport(Client()).do("POST", "/p", body={"a": 1}) == {"method": "POST", "path": "/p", "body": {"a": 1}, "query": None}


def test_tools_read_index_and_space_from_the_environment(monkeypatch):
    for name in ("LARKMOOR_INDEX", "LARKMOOR_GENIE_SPACE_ID", "LARKMOOR_SEARCH_QUERY_TYPE"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(lt.ToolError, match="LARKMOOR_INDEX, LARKMOOR_GENIE_SPACE_ID"):
        lt.LarkmoorTools.from_env(transport=FakeTransport([]))
    monkeypatch.setenv("LARKMOOR_INDEX", INDEX)
    monkeypatch.setenv("LARKMOOR_GENIE_SPACE_ID", SPACE)
    fake = FakeTransport([("POST", f"/indexes/{INDEX}/query", SEARCH_RESPONSE)])
    tools = lt.LarkmoorTools.from_env(transport=fake)
    assert tools.query_type == "HYBRID" and tools.search_documents("q", k=2).chunks[0].doc_id == "DOC-02"


def test_package_has_no_hard_coded_ids_and_builds_as_a_wheel():
    code = "".join(p.read_text() for p in (ROOT / "src" / "larkmoor_tools" / "larkmoor_tools").glob("*.py"))
    assert SPACE not in code and "as1063" not in code and "7bbe2fca8b4e88bd" not in code
    project = (ROOT / "src" / "larkmoor_tools" / "pyproject.toml").read_text()
    assert 'name = "larkmoor-tools"' in project and "databricks-sdk" in project


# --- live (skipped unless LARKMOOR_LIVE=1, e.g. DATABRICKS_CONFIG_PROFILE=larkmoor LARKMOOR_LIVE=1 pytest -k live) --
live = pytest.mark.skipif(os.environ.get("LARKMOOR_LIVE") != "1", reason="set LARKMOOR_LIVE=1 to call Databricks")


@live
def test_live_search_finds_d1_and_genie_answers_t1():
    t = lt.default_transport()
    tools = lt.LarkmoorTools(index=INDEX, genie_space_id=lt.find_space_id(t, "Larkmoor sales (as1063)"), transport=t)
    hits = tools.search_documents("What is the maximum discount the trade promotion policy allows on a Snacks promotion?", k=3)
    assert ("DOC-02", 2) in [(c.doc_id, c.page) for c in hits.chunks]
    answer = tools.ask_genie("What was Larkmoor's total net revenue in Q2 FY2026?")
    assert answer.ok and any("11562551.25" in str(cell) for row in answer.rows for cell in row)


def test_ci_checks_use_the_package_with_the_sdk_installed_first():
    for script in ("check_retrieval.py", "check_genie.py"):
        code = (ROOT / "scripts" / script).read_text()
        assert "import larkmoor_tools" in code and "subprocess" not in code
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    deploy = ci[ci.index("  deploy:"):]
    assert deploy.index("databricks-sdk==") < deploy.index("scripts/check_retrieval.py") < deploy.index("scripts/check_genie.py")
