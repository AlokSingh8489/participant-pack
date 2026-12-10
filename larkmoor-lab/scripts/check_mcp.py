"""Task 2.9: check the MCP server mcp-<schema>: list its tools and call each once (D1 and T1).

Speaks MCP's streamable HTTP directly (JSON-RPC over POST, reply as JSON or as server-sent events), so CI needs
no MCP client library. Against the deployed app it signs in like check_chat.py: the SDK's default login (the deploy
service principal in CI, the `larkmoor` profile locally).

    python3 scripts/check_mcp.py --app mcp-as1063           # CI, after `bundle run mcp_app`
    python3 scripts/check_mcp.py --url http://localhost:8000
"""

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_chat import ANSWERS, app_endpoint, expected_docs, has_fact, required_facts  # noqa: E402

TOOLS = {"search_documents", "query_sales"}
PROTOCOL = "2025-06-18"


def rpc_body(method: str, params: dict, request_id: int) -> dict:
    return {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}


def parse_reply(content_type: str, raw: str) -> dict:
    """The JSON-RPC message from a plain JSON reply or from the `data:` lines of an event stream."""
    if "text/event-stream" in content_type:
        for line in raw.splitlines():
            if line.startswith("data:") and line[5:].strip():
                message = json.loads(line[5:])
                if "result" in message or "error" in message:
                    return message
        raise ValueError(f"no JSON-RPC reply in event stream: {raw[:200]}")
    return json.loads(raw)


def call(url: str, headers: dict, method: str, params: dict, request_id: int, timeout: int = 300) -> dict:
    request = urllib.request.Request(
        f"{url}/mcp", method="POST", data=json.dumps(rpc_body(method, params, request_id)).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                 "MCP-Protocol-Version": PROTOCOL, **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        message = parse_reply(response.headers.get("Content-Type", ""), response.read().decode())
    if "error" in message:
        raise RuntimeError(f"{method}: {message['error']}")
    return message["result"]


def tool_output(result: dict) -> dict:
    """A tool's returned dict: structuredContent, or the JSON in its first text content."""
    if result.get("isError"):
        raise RuntimeError(f"tool error: {result.get('content')}")
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    return json.loads(result["content"][0]["text"])


def check_search(output: dict, answer: dict) -> list:
    """D1: the expected document is among the passages and a passage holds the expected fact."""
    if output.get("error"):
        return [f"search error: {output['error']}"]
    chunks = output.get("chunks", [])
    problems = [f"{d} not in results" for d in expected_docs(answer) if d not in {c["doc_id"] for c in chunks}]
    if not all(c.get("citation") for c in chunks):
        problems.append("a passage has no citation")
    text = " ".join(c["text"] for c in chunks)
    problems += [f"missing {f}" for f in required_facts(answer) if f.lower() not in text.lower()]
    return problems


def check_sales(output: dict, answer: dict) -> list:
    """T1: Genie completed, ran SQL on a gold table, and the rows hold the expected number."""
    if output.get("status") != "COMPLETED" or output.get("error"):
        return [f"Genie status {output.get('status')}: {output.get('error')}"]
    problems = [] if output.get("sql") else ["no SQL"]
    if not any(t.startswith("gold_") or t.startswith("mv_") for t in output.get("tables", [])):
        problems.append(f"no gold table in {output.get('tables')}")
    rows = json.dumps(output.get("rows", []))
    problems += [f"missing {f}" for f in required_facts(answer) if not has_fact(rows, f)]
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    where = parser.add_mutually_exclusive_group(required=True)
    where.add_argument("--url", help="server base URL, e.g. http://localhost:8000")
    where.add_argument("--app", help="Databricks App name, e.g. mcp-as1063")
    parser.add_argument("--show", action="store_true", help="print each tool's output")
    args = parser.parse_args()

    url, headers = (args.url.rstrip("/"), {}) if args.url else app_endpoint(args.app)
    by_id = {a["id"]: a for a in json.loads(ANSWERS.read_text())}
    print(f"MCP server at {url}/mcp")

    info = call(url, headers, "initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                              "clientInfo": {"name": "check_mcp", "version": "1"}}, 1)
    print(f"server {info.get('serverInfo', {}).get('name')} (protocol {info.get('protocolVersion')})")
    listed = {t["name"]: t for t in call(url, headers, "tools/list", {}, 2)["tools"]}
    failures = []
    if set(listed) != TOOLS:
        failures.append(f"tools are {sorted(listed)}, expected {sorted(TOOLS)}")
    print(f"tools: {sorted(listed)}")

    cases = [("D1", "search_documents", {"query": by_id["D1"]["question"], "k": 5}, check_search),
             ("T1", "query_sales", {"question": by_id["T1"]["question"]}, check_sales)]
    for request_id, (qid, tool, arguments, check) in enumerate(cases, start=3):
        if tool not in listed:
            continue
        start = time.monotonic()
        try:
            output = tool_output(call(url, headers, "tools/call", {"name": tool, "arguments": arguments}, request_id))
            problems = check(output, by_id[qid])
        except Exception as error:  # report every failure, then fail the step
            output, problems = {}, [f"{type(error).__name__}: {error}"]
        seconds = time.monotonic() - start
        print(f"{qid}  {tool:17} {'OK  ' if not problems else 'FAIL'} {seconds:5.1f}s {'; '.join(problems)}")
        if args.show:
            print(json.dumps(output, indent=2)[:3000])
        failures += [f"{qid}: {p}" for p in problems]

    if failures:
        print(f"{len(failures)} problem(s)")
        return 1
    print("both tools listed and answered correctly")
    return 0


if __name__ == "__main__":
    sys.exit(main())
