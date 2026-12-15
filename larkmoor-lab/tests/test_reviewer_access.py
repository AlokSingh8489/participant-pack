"""Task 3.5: the reviewer group's access is declared in the bundle, so every deploy re-applies it."""

from pathlib import Path

import yaml

RES = Path(__file__).resolve().parents[1] / "resources"
GROUP = "ai-native-reviewers"


def resources(name: str) -> dict:
    return yaml.safe_load((RES / name).read_text())["resources"]


def test_apps_are_usable():
    assert {"group_name": GROUP, "level": "CAN_USE"} in resources("chat_app.yml")["apps"]["chat_app"]["permissions"]
    assert {"group_name": GROUP, "level": "CAN_USE"} in resources("mcp_app.yml")["apps"]["mcp_app"]["permissions"]


def test_genie_and_dashboard_can_be_run():
    assert {"group_name": GROUP, "level": "CAN_RUN"} in resources("genie.yml")["genie_spaces"]["larkmoor_sales"]["permissions"]
    assert {"group_name": GROUP, "level": "CAN_RUN"} in resources("dashboard.yml")["dashboards"]["sales_dashboard"]["permissions"]


def test_read_only_schema_access():
    grants = resources("storage.yml")["schemas"]["larkmoor"]["grants"]
    assert {"principal": GROUP, "privileges": ["USE_SCHEMA", "SELECT"]} in grants


def test_no_reviewer_permission_above_use_or_run():
    text = "".join(p.read_text() for p in RES.glob("*.yml"))
    for level in ("CAN_MANAGE", "CAN_EDIT", "MODIFY", "ALL_PRIVILEGES"):
        for block in text.split("- group_name: " + GROUP)[1:]:
            assert level not in block.split("\n")[1], level
