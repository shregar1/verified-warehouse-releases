from typing import Self

from pydantic import model_validator

from constants.warehouse import WarehouseLimit, WarehousePattern
from dtos.request.product.abstraction import IProductRequestDTO
from utilities.pydantic import IntegerField, StringField


class ProductFetchQueryDTO(IProductRequestDTO):
    """The query part of a product read. Bound on its own, so that a window too far is a 422."""

    release: str | None = StringField(
        default=None,
        allow_empty=False,
        pattern=WarehousePattern.RELEASE_ID,
        description="Release to read. Left out, the active one. Send it again to page through one release.",
        examples=["5d41402abc4b2a76b9719d911017c592"],
    )
    limit: int = IntegerField(
        default=WarehouseLimit.READ_ROWS_DEFAULT,
        ge=1,
        le=WarehouseLimit.READ_ROWS_MAX,
        description="Rows to return",
    )
    offset: int = IntegerField(
        default=0,
        ge=0,
        le=WarehouseLimit.READ_WINDOW_MAX - 1,
        description=(
            "Rows to skip before the first one returned. "
            f"offset plus limit can be at most {WarehouseLimit.READ_WINDOW_MAX}."
        ),
    )

    @model_validator(mode="after")
    def _within_window(self) -> Self:
        if self.offset + self.limit > WarehouseLimit.READ_WINDOW_MAX:
            raise ValueError(f"offset plus limit cannot exceed {WarehouseLimit.READ_WINDOW_MAX}")
        return self

    @property
    def entity(self) -> str:
        return "ProductFetchQueryDTO"


class ProductFetchRequestDTO(ProductFetchQueryDTO):
    # Takes every name that the path lets through, a blank one too: a name that is not declared is for
    # the registry to answer with 404. Refusing it here, inside a handler, would be answered 500.
    name: str = StringField(max_length=255, description="Data product", examples=["daily_region_sales"])

    @property
    def entity(self) -> str:
        return "ProductFetchRequestDTO"
