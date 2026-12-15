"""Unit tests for choosing which existing resources to bind (no Databricks calls)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from adopt_existing_resources import ADOPT, to_bind  # noqa: E402

SMALL = (("schemas", "larkmoor", "cat.sch"), ("apps", "chat_app", "chat-x"))


def test_unbound_keys_are_bound():
    resources = {"schemas": {"larkmoor": {"id": None}}, "apps": {"chat_app": {}}}
    assert to_bind(resources, SMALL) == [("larkmoor", "cat.sch"), ("chat_app", "chat-x")]


def test_bound_keys_are_skipped():
    resources = {"schemas": {"larkmoor": {"id": "cat.sch"}}, "apps": {"chat_app": {"id": "chat-x"}}}
    assert to_bind(resources, SMALL) == []


def test_keys_missing_from_bundle_are_skipped():
    assert to_bind({"schemas": {"larkmoor": {"id": None}}}, SMALL) == [("larkmoor", "cat.sch")]


def test_every_adopt_key_exists_in_the_bundle():
    root = Path(__file__).resolve().parents[1] / "resources"
    text = "\n".join(p.read_text() for p in root.glob("*.yml"))
    for _, key, _ in ADOPT:
        assert f"    {key}:" in text, key
