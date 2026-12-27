"""The declared data products: their squads, dependencies, grains and SQL.

PRODUCTS is read at call time, never copied at import, so that a test can patch.dict it. The sql of a
product names the artifact of each dependency with a {dependency} placeholder. Its reference reads only
the source tables, and the artifact must hold exactly the rows of the reference.
"""

from typing import Final

from constants.warehouse.squad import Squad
from dtos.warehouse.product import ProductDTO

PRODUCTS: Final[dict[str, ProductDTO]] = {
    "line_financials": ProductDTO(
        name="line_financials",
        squad=Squad.SHARED_MODELS,
        dependencies=(),
        grain=("order_id", "line_number"),
        sql="""
        SELECT l_orderkey AS order_id, l_linenumber AS line_number,
               l_shipdate AS ship_date, l_shipmode AS ship_mode,
               l_commitdate >= l_receiptdate AS on_time,
               CAST(l_extendedprice * (1 - l_discount) AS DECIMAL(24,4)) AS net
        FROM lineitem
        """,
        reference="""
        SELECT l_orderkey AS order_id, l_linenumber AS line_number,
               l_shipdate AS ship_date, l_shipmode AS ship_mode,
               l_receiptdate <= l_commitdate AS on_time,
               CAST(l_extendedprice - l_extendedprice * l_discount AS DECIMAL(24,4)) AS net
        FROM lineitem
        """,
    ),
    "daily_region_sales": ProductDTO(
        name="daily_region_sales",
        squad=Squad.SALES,
        dependencies=("line_financials",),
        grain=("order_date", "region"),
        sql="""
        SELECT o_orderdate AS order_date, r_name AS region, count(*) AS lines, sum(net) AS net
        FROM {line_financials}
        JOIN orders ON order_id = o_orderkey
        JOIN customer ON o_custkey = c_custkey
        JOIN nation ON c_nationkey = n_nationkey
        JOIN region ON n_regionkey = r_regionkey
        GROUP BY 1, 2
        """,
        reference="""
        WITH geography AS (
            SELECT c_custkey, r_name FROM region
            JOIN nation ON r_regionkey = n_regionkey
            JOIN customer ON n_nationkey = c_nationkey
        ), totals AS (
            SELECT l_orderkey, count(*) AS lines,
                   sum(CAST(l_extendedprice - l_extendedprice * l_discount AS DECIMAL(24,4))) AS net
            FROM lineitem GROUP BY l_orderkey
        )
        SELECT o_orderdate AS order_date, r_name AS region,
               CAST(sum(lines) AS BIGINT) AS lines, sum(net) AS net
        FROM totals JOIN orders ON l_orderkey = o_orderkey
        JOIN geography ON c_custkey = o_custkey
        GROUP BY 1, 2
        """,
    ),
    "daily_shipmode_performance": ProductDTO(
        name="daily_shipmode_performance",
        squad=Squad.FULFILLMENT,
        dependencies=("line_financials",),
        grain=("ship_date", "ship_mode"),
        sql="""
        SELECT ship_date, ship_mode, count(*) AS lines, countif(on_time)::BIGINT AS on_time_lines
        FROM {line_financials} GROUP BY 1, 2
        """,
        reference="""
        SELECT l_shipdate AS ship_date, l_shipmode AS ship_mode, count(*) AS lines,
               count(*) FILTER (WHERE l_receiptdate <= l_commitdate) AS on_time_lines
        FROM lineitem GROUP BY 1, 2
        """,
    ),
    "monthly_commercial_summary": ProductDTO(
        name="monthly_commercial_summary",
        squad=Squad.REPORTING,
        dependencies=("daily_region_sales", "daily_shipmode_performance"),
        grain=("month",),
        sql="""
        WITH sales AS (
            SELECT date_trunc('month', order_date) AS month, sum(net) AS booked_net
            FROM {daily_region_sales} GROUP BY 1
        ), shipping AS (
            SELECT date_trunc('month', ship_date) AS month, sum(lines) AS shipped_lines,
                   sum(on_time_lines) AS on_time_lines
            FROM {daily_shipmode_performance} GROUP BY 1
        )
        SELECT month, coalesce(booked_net, 0) AS booked_net,
               coalesce(shipped_lines, 0)::BIGINT AS shipped_lines,
               coalesce(on_time_lines, 0)::BIGINT AS on_time_lines
        FROM sales FULL JOIN shipping USING (month)
        """,
        reference="""
        WITH events AS (
            SELECT date_trunc('month', o_orderdate) AS month,
                   CAST(l_extendedprice - l_extendedprice * l_discount AS DECIMAL(24,4)) AS net,
                   0 AS shipped, 0 AS on_time
            FROM orders JOIN lineitem ON o_orderkey = l_orderkey
            UNION ALL
            SELECT date_trunc('month', l_shipdate), 0, 1,
                   CASE WHEN l_receiptdate <= l_commitdate THEN 1 ELSE 0 END
            FROM lineitem
        )
        SELECT month, sum(net) AS booked_net, sum(shipped)::BIGINT AS shipped_lines,
               sum(on_time)::BIGINT AS on_time_lines
        FROM events GROUP BY 1
        """,
    ),
}
