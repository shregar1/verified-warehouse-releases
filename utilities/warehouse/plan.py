"""Provide plan warehouse utilities operations.

Import dependency_levels from utilities.warehouse.plan.

Class:
    None.

Method:
    dependency_levels(products=...) (Iterator): Return dependency levels.

Var:
    None.

Example:
    >>> from utilities.warehouse.plan import dependency_levels
    >>> from inspect import signature
    >>> 'products' in signature(dependency_levels).parameters
    True
"""

from constants.warehouse.product import PRODUCTS
from utilities.warehouse.abstraction import IWarehouseUtility


def dependency_levels(products=PRODUCTS):
    """Return dependency levels.

    Args:
        products (Iterable[str]): Product names or definitions involved in the operation.

    Returns:
        Iterator: Values yielded during dependency levels.

    Raises:
        None.
    """
    with IWarehouseUtility.step(__name__, "warehouse.dependency_levels"):
        levels = list(_levels(products))
    yield from levels


def _levels(products):
    """Validate the graph and yield groups that can execute in parallel.

    Args:
        products (Iterable[str]): Product names or definitions involved in the operation.

    Returns:
        Iterator: Values yielded during levels.

    Raises:
        ValueError: Cycle or unknown dependency among sorted(remaining).
    """
    remaining = set(products)
    satisfied = set()
    while remaining:
        ready = sorted(name for name in remaining if set(products[name].dependencies) <= satisfied)
        if not ready:
            raise ValueError(f"Cycle or unknown dependency among {sorted(remaining)}")
        yield ready
        satisfied.update(ready)
        remaining.difference_update(ready)
