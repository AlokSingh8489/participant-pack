"""Larkmoor sales assistant agent (task 2.8, SAD section 3.3).

Based on the Databricks agent-openai-agents-sdk template: an MLflow ResponsesAgent served by the MLflow
AgentServer (POST /responses), with MLflow tracing. Changed from the template: exactly two tools
(search_documents, ask_genie, see tools.py), the generated system prompt (system_prompt.md, from
scripts/build_prompt.py) and a cap on agent turns. The tools run as the app's service principal.
"""

import asyncio
import contextvars
import logging
import os
from typing import AsyncGenerator, Optional

import mlflow
from agents import Agent, Runner, function_tool, set_default_openai_api, set_default_openai_client
from agents.tracing import set_trace_processors
from databricks_openai import AsyncDatabricksOpenAI
from mlflow.genai.agent_server import invoke, stream
from mlflow.types.responses import (
    ResponsesAgentRequest,
    ResponsesAgentResponse,
    ResponsesAgentStreamEvent,
)

from agent_server import tools
from agent_server.history import normalize_history_items
from agent_server.utils import get_session_id, process_agent_stream_events

# The model comes from the app's `llm-endpoint` resource (resources/chat_app.yml); the default is for local runs.
LLM_MODEL = os.getenv("LLM_MODEL", "databricks-claude-sonnet-5-5")
MAX_TURNS = int(os.getenv("AGENT_MAX_TURNS", "10"))  # model calls per question; stops tool loops
print(f"Agent model: {LLM_MODEL}, max turns {MAX_TURNS}", flush=True)

logger = logging.getLogger(__name__)

# Task 3.2: off for one request when it sends custom_inputs {"ontology": false}; then the prompt has no ontology
# section and search ignores doc_id (the ontology's document filter). Tool calls run in the request's context.
ONTOLOGY = contextvars.ContextVar("ontology", default=True)

set_default_openai_client(AsyncDatabricksOpenAI())
set_default_openai_api("chat_completions")
set_trace_processors([])  # only use mlflow for trace processing
mlflow.openai.autolog()
logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)


@function_tool
async def search_documents(query: str, doc_id: Optional[str] = None) -> str:
    """Search Larkmoor's 10 documents (policies, agreement, catalog, plans, research) for passages that answer the query.

    Args:
        query: What to look for, in plain words (e.g. "maximum discount by category").
        doc_id: Optional document to search in, e.g. "DOC-02"; leave empty to search all documents.

    Returns JSON with passages; cite each as its cite_as value (title, doc id, page).
    """
    return await asyncio.to_thread(tools.search_documents, query, doc_id if ONTOLOGY.get() else None)


@function_tool
async def ask_genie(question: str) -> str:
    """Ask Genie a question about Larkmoor's sales data; it writes and runs SQL on the sales tables.

    Args:
        question: One clear question in plain English, with names resolved (SKUs, distributor ids, quarter labels)
            and any limits, rates or SKU lists from the documents written in.

    Returns JSON with Genie's answer, the SQL it ran, the tables used and the result rows.
    """
    return await asyncio.to_thread(tools.ask_genie, question)


def create_agent(ontology: bool = True) -> Agent:
    return Agent(
        name="Larkmoor sales assistant",
        instructions=tools.system_prompt(ontology),
        model=LLM_MODEL,
        tools=[search_documents, ask_genie],
    )


@invoke()
async def invoke_handler(request: ResponsesAgentRequest) -> ResponsesAgentResponse:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    ontology = tools.ontology_enabled(request.custom_inputs)
    ONTOLOGY.set(ontology)
    mlflow.update_current_trace(tags={"larkmoor.ontology": str(ontology).lower()})
    messages = normalize_history_items([i.model_dump() for i in request.input])
    result = await Runner.run(create_agent(ontology), messages, max_turns=MAX_TURNS)
    return ResponsesAgentResponse(output=[item.to_input_item() for item in result.new_items])


@stream()
async def stream_handler(request: ResponsesAgentRequest) -> AsyncGenerator[ResponsesAgentStreamEvent, None]:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    ontology = tools.ontology_enabled(request.custom_inputs)
    ONTOLOGY.set(ontology)
    mlflow.update_current_trace(tags={"larkmoor.ontology": str(ontology).lower()})
    messages = normalize_history_items([i.model_dump() for i in request.input])
    result = Runner.run_streamed(create_agent(ontology), input=messages, max_turns=MAX_TURNS)
    async for event in process_agent_stream_events(result.stream_events()):
        yield event
