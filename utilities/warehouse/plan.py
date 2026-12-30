from abstractions.abstraction import ILayer
from constants.warehouse.product import PRODUCTS


def dependency_levels(products=PRODUCTS):
    with ILayer.step(__name__, "warehouse.dependency_levels"):
        levels = list(_levels(products))
    yield from levels


def _levels(products):
    """Validate the graph and yield groups that can execute in parallel."""
    remaining = set(products)
    satisfied = set()
    while remaining:
        ready = sorted(name for name in remaining if set(products[name].dependencies) <= satisfied)
        if not ready:
            raise ValueError(f"Cycle or unknown dependency among {sorted(remaining)}")
        yield ready
        satisfied.update(ready)
        remaining.difference_update(ready)
