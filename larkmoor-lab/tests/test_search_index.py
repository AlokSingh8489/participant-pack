"""Task 2.5: the AI Search index resource, its CI sync and the retrieval check."""

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_retrieval  # noqa: E402
import sync_search_index  # noqa: E402

SEARCH = yaml.safe_load((ROOT / "resources" / "search.yml").read_text())["resources"]
INDEX = SEARCH["vector_search_indexes"]["docs_chunks_index"]


def test_index_is_a_triggered_delta_sync_on_docs_chunks():
    spec = INDEX["delta_sync_index_spec"]
    assert INDEX["index_type"] == "DELTA_SYNC" and INDEX["primary_key"] == "chunk_id"
    assert spec["source_table"] == "${var.catalog}.${var.schema}.docs_chunks"
    assert spec["pipeline_type"] == "TRIGGERED"
    assert spec["embedding_source_columns"] == [{"name": "text", "embedding_model_endpoint_name": "databricks-gte-large-en"}]
    assert INDEX["endpoint_name"] == "${resources.vector_search_endpoints.docs_search.name}"


def test_config_has_no_columns_to_sync_so_deploys_do_not_recreate_the_index():
    """Found in the 2.6 deploy (run 47784407037): the API does not return columns_to_sync, so the CLI planned to
    recreate the index on every deploy and CI stopped. The live index keeps the 9 columns it was created with."""
    assert "columns_to_sync" not in INDEX["delta_sync_index_spec"]


def test_developer_can_query_the_index():
    assert {"principal": "${var.developer_user}", "privileges": ["SELECT"]} in INDEX["grants"]


def test_ci_syncs_then_checks_retrieval_after_the_chunks_job():
    ci = (ROOT.parent / ".github" / "workflows" / "ci.yml").read_text()
    order = ["bundle run -t workshop docs_chunks_job", "scripts/sync_search_index.py", "scripts/check_retrieval.py"]
    positions = [ci.index(step) for step in order]
    assert positions == sorted(positions)


def test_retrieval_cases_are_the_document_questions_with_their_pages():
    cases = {answer_id: expected for answer_id, _, expected in check_retrieval.cases()}
    assert cases == {
        "D1": {("DOC-02", 2)},
        "D2": {("DOC-07", 1)},
        "D3": {("DOC-08", 1)},
        "D4": {("DOC-09", 1)},
    }


def test_index_states():
    assert sync_search_index.is_idle("ONLINE_NO_PENDING_UPDATE", True)
    assert not sync_search_index.is_idle("ONLINE_TRIGGERED_UPDATE", True)
    assert not sync_search_index.is_idle("PROVISIONING_INITIAL_SNAPSHOT", False)
    assert sync_search_index.is_failed("OFFLINE_FAILED")
    assert sync_search_index.state_of({"status": {"detailed_state": "ONLINE_NO_PENDING_UPDATE", "ready": True, "indexed_row_count": 19}}) == (
        "ONLINE_NO_PENDING_UPDATE", True, 19, "")
