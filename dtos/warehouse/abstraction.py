from collections.abc import Iterator, Mapping
from typing import Annotated, Any

from pydantic import AfterValidator, ConfigDict, PlainSerializer, StringConstraints

from constants.warehouse import WarehousePattern
from dtos.abstraction import IDTO

ReleaseID = Annotated[str, StringConstraints(pattern=WarehousePattern.RELEASE_ID)]
ArtifactID = Annotated[str, StringConstraints(pattern=WarehousePattern.ARTIFACT_ID)]
ContractDigest = Annotated[str, StringConstraints(pattern=WarehousePattern.CONTRACT)]
ProductName = Annotated[str, StringConstraints(pattern=WarehousePattern.NAME, max_length=255)]


class ReadOnlyMapping(Mapping[str, Any]):
    """A mapping that cannot be changed. Unlike MappingProxyType, it can be copied."""

    __slots__ = ("_items",)

    def __init__(self, items: Mapping[str, Any]) -> None:
        self._items = dict(items)

    def __getitem__(self, key: str) -> Any:
        return self._items[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def __repr__(self) -> str:
        return repr(self._items)


# {product: artifact}. Read-only, so a release or a candidate never changes once made.
Manifest = Annotated[
    Mapping[ProductName, ArtifactID],
    AfterValidator(ReadOnlyMapping),
    PlainSerializer(dict, return_type=dict[str, str]),
]


class IWarehouseDTO(IDTO):
    # A record of the warehouse does not change once made.
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)
