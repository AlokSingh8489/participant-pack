"""Task 2.5 (CI): sync the AI Search index from docs_chunks and wait until it is up to date.

The index is TRIGGERED, so it changes only when this runs. Steps: wait until the index is online (on the first deploy
it is still provisioning), trigger a sync, wait until no update is pending, and fail if it holds no rows.
Uses the Databricks CLI with the caller's credentials (in CI: the deploy service principal).

    python3 scripts/sync_search_index.py --index ai_workshop.as1063.docs_chunks_index [--timeout-min 40]
"""

import argparse
import json
import subprocess
import sys
import time


def databricks(*args: str) -> dict:
    result = subprocess.run(["databricks", *args, "-o", "json"], capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip())
    return json.loads(result.stdout or "{}")


def state_of(index: dict) -> tuple:
    """(detailed_state, ready, indexed_row_count, message) from a get-index response."""
    status = index.get("status") or {}
    return (
        status.get("detailed_state") or "",
        bool(status.get("ready")),
        int(status.get("indexed_row_count") or 0),
        status.get("message") or "",
    )


def is_failed(detailed_state: str) -> bool:
    return "FAILED" in detailed_state


def is_idle(detailed_state: str, ready: bool) -> bool:
    """Online with nothing left to sync."""
    return ready and detailed_state.startswith("ONLINE") and "NO_PENDING_UPDATE" in detailed_state


def wait(name: str, deadline: float, what: str) -> tuple:
    last = None
    while True:
        state = state_of(databricks("vector-search-indexes", "get-index", name))
        if state[:3] != last:
            print(f"  {what}: {state[0]} ready={state[1]} rows={state[2]} {state[3][:200]}", flush=True)
            last = state[:3]
        if is_failed(state[0]):
            raise SystemExit(f"index {name} failed: {state[3]}")
        if is_idle(state[0], state[1]):
            return state
        if time.time() > deadline:
            raise SystemExit(f"timed out waiting for {name} ({what}); last state {state[0]}")
        time.sleep(20)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--index", required=True)
    parser.add_argument("--timeout-min", type=float, default=40)
    args = parser.parse_args()
    deadline = time.time() + args.timeout_min * 60

    print(f"waiting for {args.index} to be online")
    wait(args.index, deadline, "before sync")
    print("triggering sync")
    subprocess.run(["databricks", "vector-search-indexes", "sync-index", args.index], check=True)
    time.sleep(10)
    state = wait(args.index, deadline, "after sync")
    if state[2] == 0:
        raise SystemExit(f"{args.index} is online but holds no rows")
    print(f"{args.index} up to date: {state[2]} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
