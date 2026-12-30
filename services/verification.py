import json
import logging

from constants.warehouse.product import PRODUCTS
from exceptions.warehouse import ContractError
from utilities.tracing import stage

logger = logging.getLogger("warehouse")


@stage(logger, "verify")
def verify(repository, connection, name, artifact):
    """Apply business checks to repository evidence in the active build transaction."""
    product = repository.products[name]
    actual, expected = repository.schemas(connection, product, artifact)
    if actual != expected:
        raise ContractError(f"{name}: schema mismatch")
    if repository.invalid_grain(connection, product, artifact):
        raise ContractError(f"{name}: duplicate or null grain")
    if repository.differs_from_reference(connection):
        raise ContractError(f"{name}: raw-source reconciliation failed")
    rows = repository.row_count(connection, artifact)
    return {"rows": rows, "schema": True, "grain": True, "reconciled": True}


def has_current_evidence(source, name, row, products=PRODUCTS):
    if row is None or row[:3] != (name, source, products[name].contract):
        return False
    checks = json.loads(row[4]) if row[4] is not None else None
    return isinstance(checks, dict) and all(
        checks.get(check) is True for check in ("schema", "grain", "reconciled")
    )
