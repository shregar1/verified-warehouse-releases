"""Product SQL and independently maintained raw-source reference queries."""

from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Product:
    owner: str
    dependencies: tuple[str, ...]
    grain: tuple[str, ...]
    sql: str
    reference: str

    @property
    def contract(self):
        # Derived from the definition, so an edited product can never reuse evidence recorded for the old one.
        definition = repr((self.dependencies, self.grain, self.sql, self.reference))
        return int(sha256(definition.encode()).hexdigest()[:7], 16)  # 28 bits fit the INTEGER column


PRODUCTS = {
    "line_financials": Product(
        "Shared models", (), ("order_id", "line_number"),
        """
        SELECT l_orderkey AS order_id, l_linenumber AS line_number,
               l_shipdate AS ship_date, l_shipmode AS ship_mode,
               l_commitdate >= l_receiptdate AS on_time,
               CAST(l_extendedprice * (1 - l_discount) AS DECIMAL(24,4)) AS net
        FROM lineitem
        """,
        """
        SELECT l_orderkey AS order_id, l_linenumber AS line_number,
               l_shipdate AS ship_date, l_shipmode AS ship_mode,
               l_receiptdate <= l_commitdate AS on_time,
               CAST(l_extendedprice - l_extendedprice * l_discount AS DECIMAL(24,4)) AS net
        FROM lineitem
        """,
    ),
    "daily_region_sales": Product(
        "Sales", ("line_financials",), ("order_date", "region"),
        """
        SELECT o_orderdate AS order_date, r_name AS region, count(*) AS lines, sum(net) AS net
        FROM {line_financials}
        JOIN orders ON order_id = o_orderkey
        JOIN customer ON o_custkey = c_custkey
        JOIN nation ON c_nationkey = n_nationkey
        JOIN region ON n_regionkey = r_regionkey
        GROUP BY 1, 2
        """,
        """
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
    "daily_shipmode_performance": Product(
        "Fulfillment", ("line_financials",), ("ship_date", "ship_mode"),
        """
        SELECT ship_date, ship_mode, count(*) AS lines, countif(on_time)::BIGINT AS on_time_lines
        FROM {line_financials} GROUP BY 1, 2
        """,
        """
        SELECT l_shipdate AS ship_date, l_shipmode AS ship_mode, count(*) AS lines,
               count(*) FILTER (WHERE l_receiptdate <= l_commitdate) AS on_time_lines
        FROM lineitem GROUP BY 1, 2
        """,
    ),
    "monthly_commercial_summary": Product(
        "Reporting", ("daily_region_sales", "daily_shipmode_performance"), ("month",),
        """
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
        """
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


def dependency_levels():
    """Validate the graph and yield groups that can execute in parallel."""
    remaining = set(PRODUCTS)
    satisfied = set()
    while remaining:
        ready = sorted(name for name in remaining if set(PRODUCTS[name].dependencies) <= satisfied)
        if not ready:
            raise ValueError(f"Cycle or unknown dependency among {sorted(remaining)}")
        yield ready
        satisfied.update(ready)
        remaining.difference_update(ready)
