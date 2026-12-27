"""The source tables that the products read: a small fixed stand-in, or generated TPC-H data.

FIXTURE_SOURCE is pure SQL: it needs no extension and no file, and it creates the same rows every
time. The TPCH statements are the only ones that install and load the extension, which a database
that has its source snapshot never needs again.

Run each statement on its own, in order, in one transaction. The tables must not exist yet. The TPCH
statements run before the engine's lock-down, which refuses to install and load an extension.
"""

from typing import Final

# Like the TPC-H tables: the columns the products read, with their types and NOT NULL. The data spans
# eight months, five regions and seven ship modes. December 1994 has sales and no shipments, July 1995
# has shipments and no sales, and some lines arrive on the day they were promised.
FIXTURE_SOURCE: Final[tuple[str, ...]] = (
    "CREATE TABLE region (r_regionkey INTEGER NOT NULL, r_name VARCHAR NOT NULL)",
    """
    INSERT INTO region VALUES
        (0, 'AFRICA'), (1, 'AMERICA'), (2, 'ASIA'), (3, 'EUROPE'), (4, 'MIDDLE EAST')
    """,
    "CREATE TABLE nation (n_nationkey INTEGER NOT NULL, n_regionkey INTEGER NOT NULL)",
    # The first ten TPC-H nations, in their TPC-H regions.
    """
    INSERT INTO nation VALUES
        (0, 0), (1, 1), (2, 1), (3, 1), (4, 4), (5, 0), (6, 3), (7, 3), (8, 2), (9, 2)
    """,
    "CREATE TABLE customer (c_custkey BIGINT NOT NULL, c_nationkey INTEGER NOT NULL)",
    # Twelve customers across all five regions. The last one never orders.
    "INSERT INTO customer SELECT k, (k * 7) % 10 FROM range(1, 13) AS t(k)",
    "CREATE TABLE orders (o_orderkey BIGINT NOT NULL, o_custkey BIGINT NOT NULL, o_orderdate DATE NOT NULL)",
    # Ninety orders, four on each Saturday from 31 December 1994 on.
    """
    INSERT INTO orders
    SELECT k, 1 + (k * 5) % 11, DATE '1994-12-31' + CAST(7 * ((k - 1) // 4) AS INTEGER)
    FROM range(1, 91) AS t(k)
    """,
    """
    CREATE TABLE lineitem (
        l_orderkey BIGINT NOT NULL, l_linenumber BIGINT NOT NULL,
        l_extendedprice DECIMAL(15,2) NOT NULL, l_discount DECIMAL(15,2) NOT NULL,
        l_shipdate DATE NOT NULL, l_commitdate DATE NOT NULL, l_receiptdate DATE NOT NULL,
        l_shipmode VARCHAR NOT NULL
    )
    """,
    # One to four lines an order, shipped one to six weeks later and received within three weeks of that.
    # They were promised from two days before the receipt to two days after it.
    """
    INSERT INTO lineitem
    WITH shipped AS (
        SELECT o_orderkey AS k, n,
               o_orderdate + CAST(7 * (1 + (o_orderkey * 3 + n) % 6) AS INTEGER) AS ship_date
        FROM orders, range(1, 5) AS t(n)
        WHERE n <= 1 + o_orderkey % 4
    ), received AS (
        SELECT k, n, ship_date, ship_date + CAST(1 + (k + n * 2) % 20 AS INTEGER) AS receipt_date
        FROM shipped
    )
    SELECT k, n,
           CAST((90000 + (k * 7919 + n * 104729) % 500000) * 0.01 AS DECIMAL(15,2)),
           CAST((k + n) % 11 * 0.01 AS DECIMAL(15,2)),
           ship_date,
           receipt_date + CAST((k * n) % 5 - 2 AS INTEGER),
           receipt_date,
           ['AIR', 'FOB', 'MAIL', 'RAIL', 'REG AIR', 'SHIP', 'TRUCK'][1 + (k + n * 3) % 7]
    FROM received
    """,
)

# The TPCH source: prepare the extension, then generate at a scale factor, the one parameter.
TPCH_PREPARE: Final[tuple[str, ...]] = ("INSTALL tpch", "LOAD tpch")
TPCH_GENERATE: Final[str] = "CALL dbgen(sf = ?)"
