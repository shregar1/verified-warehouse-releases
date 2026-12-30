"""Provide verification services operations.

Import verify, has_current_evidence from services.verification. Resolve the service through its dependency provider before invoking business operations.

Class:
    None.

Method:
    verify(repository, connection, name, artifact) (dict): Apply business checks to repository evidence in the active build transaction.
    has_current_evidence(source, name, row, products=...) (bool): Check whether has current evidence.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from services.verification import verify
    >>> from inspect import signature
    >>> 'repository' in signature(verify).parameters
    True
"""

import json
import logging

from constants.warehouse.product import PRODUCTS
from dependencies.exception import ExceptionDependency
from dependencies.utility import UtilityDependency
from exceptions.warehouse import ContractError

stage = UtilityDependency("stage").get()


logger = logging.getLogger("warehouse")


@stage(logger, "verify")
def verify(repository, connection, name, artifact):
    """Apply business checks to repository evidence in the active build transaction.

    Args:
        repository (Any): Data access implementation for this operation.
        connection (Connection): Open database connection for this unit of work.
        name (Any): Name that identifies the requested item.
        artifact (str): Physical table holding a product version.

    Returns:
        dict: Verify result.

    Raises:
        ContractError: Name: schema mismatch. Name: duplicate or null grain. Name: raw-source reconciliation failed.
    """
    product = repository.products[name]
    actual, expected = repository.schemas(connection, product, artifact)
    if actual != expected:
        raise ExceptionDependency.create(ContractError, f"{name}: schema mismatch")
    if repository.invalid_grain(connection, product, artifact):
        raise ExceptionDependency.create(ContractError, f"{name}: duplicate or null grain")
    if repository.differs_from_reference(connection, product):
        raise ExceptionDependency.create(ContractError, f"{name}: raw-source reconciliation failed")
    rows = repository.row_count(connection, artifact)
    return {"rows": rows, "schema": True, "grain": True, "reconciled": True}


def has_current_evidence(source, name, row, products=PRODUCTS):
    """Check whether has current evidence.

    Args:
        source (str): Source snapshot or input from which records are derived.
        name (Any): Name that identifies the requested item.
        row (Any): Row.
        products (Iterable[str]): Product names or definitions involved in the operation.

    Returns:
        bool: Whether the current evidence condition holds.

    Raises:
        None.
    """
    if row is None or row[:3] != (name, source, products[name].contract):
        return False
    checks = json.loads(row[4]) if row[4] is not None else None
    return isinstance(checks, dict) and all(
        checks.get(check) is True for check in ("schema", "grain", "reconciled")
    )
