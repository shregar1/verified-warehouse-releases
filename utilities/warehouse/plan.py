from constants.warehouse.product import PRODUCTS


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
