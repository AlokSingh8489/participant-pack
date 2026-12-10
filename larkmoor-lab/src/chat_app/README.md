# chat-as1063: Larkmoor sales assistant chatbot (task 2.8)

An MLflow `ResponsesAgent` served by the MLflow AgentServer (`POST /responses`) with the template's chat UI,
running on Databricks-hosted Claude with exactly two tools:

- `search_documents(query, doc_id)`: AI Search over the 10 documents (`docs_chunks_index`).
- `ask_genie(question)`: the Genie space over the gold tables and the metric view.

Both are thin wrappers (`agent_server/tools.py`) over `larkmoor_tools`, a vendored copy of `src/larkmoor_tools`
(refresh with `python3 scripts/vendor_tools.py`; a test fails if the copy differs). The system prompt
(`agent_server/system_prompt.md`) is generated from `ontology/larkmoor.yaml` by `scripts/build_prompt.py`.

Deployed by the bundle (`resources/chat_app.yml`) and started by CI; never deploy by hand.

## Run locally (with your own login)

```bash
cd larkmoor-lab/src/chat_app
cat > .env <<'ENV'
DATABRICKS_CONFIG_PROFILE=larkmoor
LARKMOOR_INDEX=ai_workshop.as1063.docs_chunks_index
LARKMOOR_GENIE_SPACE_ID=<space id>
MLFLOW_TRACKING_URI=databricks
ENV
uv run start-server          # API only, http://localhost:8000/responses
uv run start-app             # API + chat UI (needs Node 22)
```

## Origin

Based on the `agent-openai-agents-sdk` template from https://github.com/databricks/app-templates (snapshot
2497548), which is provided under the Databricks License. Files kept from the template: `agent_server/history.py`,
`security.py`, `start_server.py`, `utils.py`, `scripts/start_app.py`, `scripts/app_diagnostics.py` (unchanged) and
`pyproject.toml` (trimmed). `agent_server/agent.py` is rewritten for this project.
