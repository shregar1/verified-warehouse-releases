from collections.abc import Mapping

from dtos.warehouse.product import ProductDTO
from exceptions.app.warehouse.errors import PlanError
from utilities.warehouse.abstraction import IWarehouseUtility


class PlanUtility(IWarehouseUtility):
    """The order in which the declared products are built."""

    def levels(self, products: Mapping[str, ProductDTO]) -> tuple[tuple[str, ...], ...]:
        """Group the products so that each depends only on products of earlier groups.

        The products of one group can be built at the same time. Names are sorted within a group. The
        whole graph is checked before anything is returned: a cycle or an unknown dependency raises
        PlanError, so nothing is staged for a graph that cannot be built.
        """
        remaining = {name: set(product.dependencies) for name, product in products.items()}
        planned: set[str] = set()
        levels: list[tuple[str, ...]] = []
        while remaining:
            ready = tuple(sorted(name for name, needed in remaining.items() if needed <= planned))
            if not ready:
                raise PlanError("Cycle or unknown dependency")
            levels.append(ready)
            planned.update(ready)
            for name in ready:
                del remaining[name]
        return tuple(levels)
