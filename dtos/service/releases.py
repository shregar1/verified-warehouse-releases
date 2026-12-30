"""Define releases service dtos types.

Import ProductQuery, RefreshCommand, RefreshClaim from dtos.service.releases.

Class:
    ProductQuery: Describe the fields carried by ProductQuery.
    RefreshCommand: Describe the fields carried by RefreshCommand.
    RefreshClaim: Describe the fields carried by RefreshClaim.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.service.releases import ProductQuery
    >>> 'name' in ProductQuery.model_fields
    True
"""

from dataclasses import dataclass

from dtos.repository.releases import ReplayKey
from dtos.service.abstraction import IServiceDTO
from models.release import Release


class ProductQuery(IServiceDTO):
    """Describe the fields carried by ProductQuery.

    Attributes:
        name (str): Name that identifies the requested item.

    Methods:
        None.

    Example:
        >>> from dtos.service.releases import ProductQuery
        >>> 'name' in ProductQuery.model_fields
        True
    """
    name: str


class RefreshCommand(IServiceDTO):
    """Describe the fields carried by RefreshCommand.

    Attributes:
        products (tuple[str, ...]): Product names or definitions involved in the operation.

    Methods:
        None.

    Example:
        >>> from dtos.service.releases import RefreshCommand
        >>> 'products' in RefreshCommand.model_fields
        True
    """
    products: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class RefreshClaim:
    """Describe the fields carried by RefreshClaim.

    Attributes:
        key (ReplayKey | None): Lookup key for the requested entry.
        previous (Release | None): Previous.

    Methods:
        None.

    Example:
        >>> from dtos.service.releases import RefreshClaim
        >>> 'key' in RefreshClaim.__dataclass_fields__
        True
    """
    key: ReplayKey | None = None
    previous: Release | None = None
