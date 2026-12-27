import logging
from collections.abc import Callable
from time import monotonic
from typing import Any

from constants.warehouse import SQUAD_LABEL
from dtos.warehouse.product import ProductDTO
from utilities.warehouse.abstraction import IWarehouseUtility


class BuildEventsUtility(IWarehouseUtility):
    """One line when the build of a product starts and one when its artifact is verified and committed.

    A line goes to the sink, by default the logger warehouse at INFO. The sink is called on the thread
    that builds, and what it raises reaches the caller.
    """

    def __init__(self, *args: Any, sink: Callable[[str], object] | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.sink = logging.getLogger("warehouse").info if sink is None else sink

    def started(self, product: ProductDTO) -> None:
        self.sink(f"START {monotonic():.3f} {SQUAD_LABEL[product.squad]}: {product.name}")

    def verified(self, product: ProductDTO, artifact_id: str, rows: int) -> None:
        self.sink(f"VERIFIED {monotonic():.3f} {product.name} {artifact_id} ({rows:,} rows)")
