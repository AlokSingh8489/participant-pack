"""Task 2.8: the chatbot app: generated prompt, exactly two tools, vendored package, bundle wiring and the CI check.

Runs without the agent SDK or MLflow: the tools are tested through agent_server/tools.py with a fake transport.
"""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "src" / "chat_app"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(APP))

import build_prompt  # noqa: E402
import check_chat  # noqa: E402
import vendor_tools  # noqa: E402
from agent_server import tools  # noqa: E402  (src/chat_app/agent_server/tools.py)

from larkmoor_tools import LarkmoorTools  # noqa: E402  (the vendored copy)

ONTO = yaml.safe_load(build_prompt.ONTOLOGY.read_text())
PROMPT = build_prompt.OUTPUT.read_text()
ANSWERS = json.loads((ROOT / "tests" / "eval" / "expected_answers.json").read_text())


def bundle(name: str) -> dict:
    return yaml.safe_load((ROOT / "resources" / name).read_text())["resources"]


# --- system prompt ---------------------------------------------------------------------------------------------
def test_prompt_is_generated_from_the_ontology_and_up_to_date():
    assert PROMPT == build_prompt.render(ONTO), "Re-run: python3 scripts/build_prompt.py"
    assert len(PROMPT) // 4 < 4000  # about 3,200 tokens: compact enough to send with every question


def test_prompt_holds_the_routing_citation_and_decline_rules():
    for rule in ("documents, the tables, or both", "FIRST find the rule in the documents", "[Title (DOC-xx), p. N]",
                 "[table: <table name Genie used>]", "I don't have that information", "Ambiguous names"):
        assert rule in PROMPT, rule


def test_prompt_carries_the_compact_ontology():
    assert all(f"| {d['id']} | {d['title']} |" in PROMPT for d in ONTO["documents"])
    assert all(r["rule"] in PROMPT for r in ONTO["rule_references"])
    assert all(t["topic"] in PROMPT for t in ONTO["out_of_scope"])
    assert all(f"\"{t['term']}\"" in PROMPT for t in ONTO["ambiguous_terms"])
    assert "Northline = D01" in PROMPT and "sea salt chips 150g / sea salt chips 150 g / sea salt kettle chips 150g = LM-SN-01" in PROMPT
    assert ONTO["fiscal"]["week_rule"] in PROMPT


def test_prompt_contains_no_policy_values():
    """ADR-0001: limits, ceilings, tiers and shelf lives are read from the documents at question time."""
    for value in ("25%", "20%", "28 days", "5.50", "6.30", "1,450,000", "1.5%", "2.0%", "210 days", "4 hours"):
        assert value not in PROMPT, value


# --- the two tools ---------------------------------------------------------------------------------------------
def test_agent_has_exactly_two_tools_and_uses_the_generated_prompt():
    code = (APP / "agent_server" / "agent.py").read_text()
    assert code.count("@function_tool") == 2
    assert "tools=[search_documents, ask_genie]" in code
    assert "instructions=tools.system_prompt(ontology)" in code and "max_turns=MAX_TURNS" in code
    assert code.count("create_agent(ontology)") == 2
    assert tools.system_prompt() == PROMPT


def test_ontology_can_be_switched_off_per_request_for_scoring():
    """Task 3.2: the ablation drops the ontology section only; the rules and tools stay."""
    off = tools.system_prompt(ontology=False)
    assert tools.ONTOLOGY_HEADING in PROMPT and tools.ONTOLOGY_HEADING not in off
    assert PROMPT.startswith(off.rstrip()) and "## Tools" in off and "### Rule map" not in off
    assert tools.ontology_enabled(None) and tools.ontology_enabled({"session_id": "x"})
    assert tools.ontology_enabled({"ontology": True}) and not tools.ontology_enabled({"ontology": False})


class Fake:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []

    def do(self, method, path, body=None, query=None):
        self.calls.append((method, path, body))
        return self.responses.pop(0)


def test_search_tool_returns_citable_passages_and_clamps_k():
    response = {"manifest": {"columns": [{"name": n} for n in ["chunk_id", "doc_id", "doc_title", "page", "section", "text", "score"]]},
                "result": {"data_array": [["DOC-02-p2-c0", "DOC-02", "Trade promotion policy", 2.0, "3. Rules", "...", 0.99]]}}
    fake = Fake(response)
    out = json.loads(tools.search_documents("max discount", doc_id="DOC-02", k=50, tools=LarkmoorTools("idx", "space", fake)))
    assert out["results"][0]["cite_as"] == "Trade promotion policy (DOC-02), p. 2"
    body = fake.calls[0][2]
    assert body["num_results"] == tools.MAX_K and json.loads(body["filters_json"]) == {"doc_id": "DOC-02"}


def test_genie_tool_returns_answer_sql_rows_and_errors():
    done = {"status": "COMPLETED", "attachments": [
        {"attachment_id": "a1", "query": {"query": "SELECT 1 FROM `c`.`s`.`gold_revenue_by_period`"}},
        {"text": {"content": "Net revenue was 11,562,551.25 USD."}}]}
    result = {"statement_response": {"manifest": {"schema": {"columns": [{"name": "net_revenue_usd"}]}, "total_row_count": 1},
                                     "result": {"data_array": [["11562551.25"]]}}}
    fake = Fake({"conversation_id": "c", "message_id": "m"}, done, result)
    out = json.loads(tools.ask_genie("T1", tools=LarkmoorTools("idx", "space", fake)))
    assert out["status"] == "COMPLETED" and out["rows"] == [["11562551.25"]] and out["tables"] == ["gold_revenue_by_period"]
    assert "11,562,551.25" in out["genie_answer"] and "error" not in out

    failed = Fake({"conversation_id": "c", "message_id": "m"}, {"status": "FAILED", "error": {"error": "warehouse stopped"}})
    out = json.loads(tools.ask_genie("T1", tools=LarkmoorTools("idx", "space", failed)))
    assert out == {"question": "T1", "status": "FAILED", "error": "warehouse stopped"}


def test_vendored_package_matches_src_larkmoor_tools():
    assert not [t for t in vendor_tools.targets() if vendor_tools.differs(t)], "Re-run: python3 scripts/vendor_tools.py"
    assert APP / "larkmoor_tools" in vendor_tools.targets()


# --- app and bundle wiring -------------------------------------------------------------------------------------
def test_app_env_comes_from_the_bundle_app_resources():
    app = bundle("chat_app.yml")["apps"]["chat_app"]
    names = {r["name"] for r in app["resources"]}
    env = yaml.safe_load((APP / "app.yaml").read_text())["env"]
    value_from = {e["name"]: e["valueFrom"] for e in env if "valueFrom" in e}
    assert value_from == {"MLFLOW_EXPERIMENT_ID": "experiment", "LLM_MODEL": "llm-endpoint",
                          "LARKMOOR_GENIE_SPACE_ID": "genie-space", "LARKMOOR_INDEX": "docs-index"}
    assert set(value_from.values()) <= names and "sql-warehouse" in names
    assert app["name"] == "chat-${var.schema}" and app["source_code_path"] == "../src/chat_app"
    endpoint = [r for r in app["resources"] if r["name"] == "llm-endpoint"][0]["serving_endpoint"]
    assert endpoint == {"name": "databricks-claude-sonnet-5-5", "permission": "CAN_QUERY"}


def test_app_service_principal_can_read_gold_and_keeps_its_access_on_redeploy():
    sp = "${resources.apps.chat_app.service_principal_client_id}"
    schema_grants = bundle("storage.yml")["schemas"]["larkmoor"]["grants"]
    assert {"principal": sp, "privileges": ["USE_SCHEMA", "SELECT"]} in schema_grants
    assert {"principal": sp, "privileges": ["SELECT"]} in bundle("search.yml")["vector_search_indexes"]["docs_chunks_index"]["grants"]
    assert {"service_principal_name": sp, "level": "CAN_RUN"} in bundle("genie.yml")["genie_spaces"]["larkmoor_sales"]["permissions"]
    assert {"service_principal_name": sp, "level": "CAN_EDIT"} in bundle("chat_app.yml")["experiments"]["chat_traces"]["permissions"]


def test_no_secrets_or_ids_in_the_app_source():
    text = "".join(p.read_text() for p in APP.rglob("*") if p.is_file() and p.suffix in {".py", ".yaml", ".toml", ".md"}
                   and ".venv" not in p.parts)
    for space_id in ("01f1f258300f154086788c91a56e5fe9", "01f1f8685e551123b4f73eeaf87f2bba"):  # old space (until 2026-12-15) and current
        assert space_id not in text.replace("<space id>", "")
    assert not re.search(r"dapi[0-9a-f]{16}", text)
    assert (APP / ".gitignore").read_text().count(".env") >= 1


# --- CI check --------------------------------------------------------------------------------------------------
def test_check_covers_the_12_examples_and_the_decline_with_facts_and_documents():
    ids = [a["id"] for a in ANSWERS]
    assert ids == ["D1", "D2", "D3", "D4", "T1", "T2", "T3", "T4", "B1", "B2", "B3", "B4", "X1"]
    for a in ANSWERS:
        if a["type"] != "decline":
            assert check_chat.required_facts(a), a["id"]
    by_id = {a["id"]: a for a in ANSWERS}
    assert check_chat.expected_docs(by_id["B4"]) == ["DOC-04"] and check_chat.expected_docs(by_id["T1"]) == []


def test_grading_reads_formatted_numbers_and_requires_the_citation():
    t1 = {a["id"]: a for a in ANSWERS}["T1"]
    assert check_chat.grade(t1, "Net revenue was **$11,562,551.25** [table: gold_revenue_by_period]") == []
    assert check_chat.grade(t1, "Net revenue was $11.5M") == ["missing 11562551.25"]
    d1 = {a["id"]: a for a in ANSWERS}["D1"]
    assert check_chat.grade(d1, "The maximum is 25%.") == ["no citation of DOC-02"]
    assert check_chat.grade(d1, "The maximum is 25% [Trade promotion policy (DOC-02), p. 2]") == []
    x1 = {a["id"]: a for a in ANSWERS}["X1"]
    assert check_chat.grade(x1, "I don’t have that information.") == []
    assert check_chat.grade(x1, "Brand X sells the most.") == ["did not decline"]


def test_reply_text_reads_messages_and_tool_calls():
    response = {"output": [{"type": "function_call", "name": "ask_genie"},
                           {"type": "message", "content": [{"type": "output_text", "text": "Answer"}]}]}
    assert check_chat.reply_text(response) == ("Answer", ["ask_genie"])


def test_ci_starts_the_app_after_deploy_then_checks_it():
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    order = ["bundle deploy -t workshop", "check_genie.py", "bundle run -t workshop chat_app", "check_chat.py --app chat-as1063"]
    positions = [ci.index(step) for step in order]
    assert positions == sorted(positions)
