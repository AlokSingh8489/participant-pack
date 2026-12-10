"""How the tools reach Databricks: one `do(method, path, body=None, query=None) -> dict` call.

Production uses the Databricks SDK's API client, so authentication is the SDK default: the app's service principal
inside a Databricks App, the deploy service principal in CI (DATABRICKS_HOST / CLIENT_ID / CLIENT_SECRET), and a CLI
profile locally (DATABRICKS_CONFIG_PROFILE=larkmoor). Tests pass a fake object with the same `do` method.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional, Protocol

RATE_LIMIT_MARKERS = ("429", "RESOURCE_EXHAUSTED", "TooManyRequests", "Too many requests", "TEMPORARILY_UNAVAILABLE")


class Transport(Protocol):
    def do(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None) -> dict: ...


class ToolError(Exception):
    """A Databricks call failed after retries."""


def is_rate_limited(error: Exception) -> bool:
    text = f"{type(error).__name__} {error} {getattr(error, 'error_code', '')}"
    return any(marker in text for marker in RATE_LIMIT_MARKERS)


class RetryingTransport:
    """Wraps a transport: retries rate-limited calls with growing waits, turns other failures into ToolError."""

    def __init__(self, inner: Transport, tries: int = 5, wait_s: float = 5.0, sleep: Callable[[float], None] = time.sleep):
        self.inner, self.tries, self.wait_s, self.sleep = inner, tries, wait_s, sleep

    def do(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None) -> dict:
        for attempt in range(self.tries):
            try:
                return self.inner.do(method, path, body=body, query=query)
            except Exception as error:  # noqa: BLE001 - any SDK or HTTP error
                if is_rate_limited(error) and attempt + 1 < self.tries:
                    self.sleep(self.wait_s * (attempt + 1))
                    continue
                raise ToolError(f"{method} {path}: {error}") from error
        raise ToolError(f"{method} {path}: still rate limited after {self.tries} tries")  # pragma: no cover


class SdkTransport:
    """The Databricks SDK API client behind the Transport interface. Imported lazily so tests need no SDK."""

    def __init__(self, client: Any = None):
        if client is None:
            from databricks.sdk import WorkspaceClient

            client = WorkspaceClient()
        self.api = client.api_client

    def do(self, method: str, path: str, body: Optional[dict] = None, query: Optional[dict] = None) -> dict:
        return self.api.do(method, path, body=body, query=query) or {}


def default_transport() -> Transport:
    return RetryingTransport(SdkTransport())
