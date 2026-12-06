"""Task 2.2c: run the generated metric view DDL on serverless jobs compute, then check the view.

Why a Python task and not a SQL task: the deploy service principal has no "Databricks SQL access" entitlement,
so it cannot create a job that runs on a SQL warehouse (first deploy failed with 403 PERMISSION_DENIED).
Serverless jobs compute runs Spark SQL without that entitlement.

Usage (job parameters): create_metric_view.py <path to mv_sales_metrics.sql> <catalog.schema>
"""

import sys
from decimal import Decimal


def statement_from(ddl_text: str) -> str:
    """The DDL without its leading -- comment lines."""
    return "\n".join(line for line in ddl_text.splitlines() if not line.startswith("--")).strip()


def main(ddl_path: str, schema: str) -> None:
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    with open(ddl_path) as f:
        spark.sql(statement_from(f.read()))
    print(f"created {schema}.mv_sales_metrics")

    view_total = spark.sql(f"SELECT MEASURE(net_revenue) AS t FROM {schema}.mv_sales_metrics").first()["t"]
    gold_total = spark.sql(f"SELECT SUM(net_revenue_usd) AS t FROM {schema}.gold_sales_enriched").first()["t"]
    print(f"net revenue: metric view {view_total}, gold {gold_total}")
    if Decimal(str(view_total)) != Decimal(str(gold_total)):
        raise SystemExit("metric view net revenue does not equal gold_sales_enriched")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
