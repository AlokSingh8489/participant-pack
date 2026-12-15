"""Bind the bundle to resources a previous CI principal created (ADR-0003, 2026-12-15).

Run by CI just before `databricks bundle deploy`, never by hand:

    python3 scripts/adopt_existing_resources.py

A bundle records what it deployed in the deploying principal's own folder. When the CI principal
changes, the new one starts with empty state and `bundle deploy` tries to create everything again,
which fails on names already taken (schema, apps) or silently duplicates (Genie space, jobs).
This script reads `bundle summary`, and every resource listed in ADOPT that the state does not
yet hold is bound to the existing workspace object with `bundle deployment bind --auto-approve`.
A key already bound, or absent from this branch's bundle, is skipped, so the step is a no-op
on every later run.
"""

import json
import subprocess
import sys

TARGET = "workshop"

# (resource type in the bundle, resource key, id of the existing workspace object)
ADOPT = (
    ("schemas", "larkmoor", "ai_workshop.as1063"),
    ("volumes", "raw", "ai_workshop.as1063.raw"),
    ("pipelines", "larkmoor_pipeline", "82b1368f-1c78-4b5a-b04b-d86d87578c44"),
    ("genie_spaces", "larkmoor_sales", "01f1f258300f154086788c91a56e5fe9"),
    ("experiments", "chat_traces", "2998447599314916"),
    ("apps", "chat_app", "chat-as1063"),
    ("apps", "mcp_app", "mcp-as1063"),
)


def to_bind(resources: dict, adopt=ADOPT) -> list:
    """(key, id) pairs from adopt whose key is in the bundle but holds no deployed id yet."""
    pending = []
    for rtype, key, rid in adopt:
        entry = resources.get(rtype, {}).get(key)
        if entry is not None and not entry.get("id"):
            pending.append((key, rid))
    return pending


def main() -> int:
    out = subprocess.run(
        ["databricks", "bundle", "summary", "-t", TARGET, "-o", "json"],
        check=True, capture_output=True, text=True,
    ).stdout
    pending = to_bind(json.loads(out).get("resources", {}))
    if not pending:
        print("All existing resources are already bound; nothing to adopt.")
        return 0
    for key, rid in pending:
        print(f"Binding {key} -> {rid}", flush=True)
        done = subprocess.run(["databricks", "bundle", "deployment", "bind", key, rid, "-t", TARGET, "--auto-approve"])
        if done.returncode != 0:
            print(f"Bind failed for {key}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
