"""Task 3.4: check the deployed dashboard: it is published, and its queries return the totals of the source data.

Runs each dataset query of src/dashboard/larkmoor_sales.lvdash.json on the warehouse (as the deploy service
principal in CI) and compares the sums with the same sums computed from data/tables/*.csv
(tests/eval/compute_ground_truth.py), to the cent.

    python3 scripts/check_dashboard.py --title "Larkmoor sales (as1063)"
"""

import argparse
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "src" / "dashboard" / "larkmoor_sales.lvdash.json"
sys.path.insert(0, str(ROOT / "tests" / "eval"))

# Sums per dataset: (label, SQL over the dataset query, function of the CSV data)
CHECKS = {
    "gold_revenue_by_period": [
        ("net revenue", "sum(net_revenue_usd)", lambda gt: sum(s["net"] for s in gt.sales)),
        ("units", "sum(units)", lambda gt: sum(int(s["units"]) for s in gt.sales)),
        ("discounts", "sum(discount_usd)", lambda gt: sum(Decimal(s["discount_usd"]) for s in gt.sales)),
        ("promo net revenue", "sum(promo_net_revenue_usd)", lambda gt: sum(s["net"] for s in gt.sales if s["promo_id"])),
    ],
    "gold_promotions_enriched": [
        ("promotions", "count(DISTINCT promo_id)", lambda gt: len(gt.promotions)),
        ("promo net revenue", "sum(promo_net_revenue_usd)", lambda gt: sum(s["net"] for s in gt.sales if s["promo_id"])),
    ],
}


def dataset_queries() -> dict:
    """{table name: SQL} from the dashboard file."""
    out = {}
    for ds in json.loads(DASHBOARD.read_text())["datasets"]:
        sql = "".join(ds["queryLines"])
        out[sql.split("FROM", 1)[1].split()[0]] = sql
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--title", required=True, help="dashboard display name")
    parser.add_argument("--catalog", default="ai_workshop")
    parser.add_argument("--schema", default="as1063")
    parser.add_argument("--warehouse", default="7bbe2fca8b4e88bd")
    args = parser.parse_args()

    import compute_ground_truth as gt
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()
    failures = []
    found = [d for d in w.lakeview.list() if d.display_name == args.title]
    if len(found) != 1:
        return print(f"expected one dashboard titled {args.title!r}, found {len(found)}") or 1
    dashboard = found[0]
    published = w.lakeview.get_published(dashboard.dashboard_id)
    print(f"dashboard {dashboard.dashboard_id} ({args.title}): published, warehouse {published.warehouse_id}")
    if published.warehouse_id != args.warehouse:
        failures.append(f"published on warehouse {published.warehouse_id}")

    for table, sql in dataset_queries().items():
        checks = CHECKS[table]
        select = ", ".join(expr for _, expr, _ in checks)
        r = w.statement_execution.execute_statement(statement=f"SELECT {select} FROM ({sql})", warehouse_id=args.warehouse,
                                                    catalog=args.catalog, schema=args.schema, wait_timeout="50s")
        if r.status.state.value != "SUCCEEDED":
            failures.append(f"{table}: {r.status.error.message if r.status.error else r.status.state}")
            continue
        for (label, _, expected), got in zip(checks, r.result.data_array[0]):
            want = Decimal(str(expected(gt)))
            ok = abs(Decimal(got) - want) <= Decimal("0.01")
            print(f"{table:26} {label:18} {'OK  ' if ok else 'FAIL'} {got} (CSV {want})")
            if not ok:
                failures.append(f"{table} {label}: {got} != {want}")

    if failures:
        print(f"{len(failures)} problem(s): " + "; ".join(failures))
        return 1
    print("dashboard published and its datasets match the source data")
    return 0


if __name__ == "__main__":
    sys.exit(main())
