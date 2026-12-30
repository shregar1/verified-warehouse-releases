import json
import logging

from constants.warehouse.product import PRODUCTS
from exceptions.warehouse import ContractError
from migrations.records import BUSINESS
from utilities.tracing import stage

logger = logging.getLogger("warehouse")


@stage(logger, "verify")
def verify(connection, name, artifact, products=PRODUCTS):
    product = products[name]
    connection.execute(f"CREATE TEMP TABLE raw_reference AS {product.reference}")

    def schema(table):
        return [row[:2] for row in connection.execute(f"DESCRIBE {table}").fetchall()]

    connection.execute(f"CREATE TEMP VIEW business_rows AS SELECT {BUSINESS} FROM {artifact}")
    if schema("business_rows") != schema("raw_reference"):
        raise ContractError(f"{name}: schema mismatch")
    grain = ", ".join(product.grain)
    has_null = " OR ".join(f"{column} IS NULL" for column in product.grain)
    if connection.execute(f"""
        SELECT 1 FROM {artifact} GROUP BY {grain}
        HAVING count(*) > 1 OR {has_null} LIMIT 1
    """).fetchone():
        raise ContractError(f"{name}: duplicate or null grain")
    if connection.execute("""
        (SELECT * FROM business_rows EXCEPT ALL SELECT * FROM raw_reference)
        UNION ALL
        (SELECT * FROM raw_reference EXCEPT ALL SELECT * FROM business_rows)
        LIMIT 1
    """).fetchone():
        raise ContractError(f"{name}: raw-source reconciliation failed")
    rows = connection.execute(f"SELECT count(*) FROM {artifact}").fetchone()[0]
    return {"rows": rows, "schema": True, "grain": True, "reconciled": True}


def has_current_evidence(source, name, row, products=PRODUCTS):
    if row is None or row[:3] != (name, source, products[name].contract):
        return False
    checks = json.loads(row[4]) if row[4] is not None else None
    return isinstance(checks, dict) and all(
        checks.get(check) is True for check in ("schema", "grain", "reconciled")
    )
