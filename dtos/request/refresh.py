"""Validate the list of products requested for a warehouse refresh.

Import Refresh from dtos.request.refresh.

Class:
    Refresh: Validate the list of products requested for a warehouse refresh.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.request.refresh import Refresh
    >>> list(Refresh(products=["monthly_commercial_summary"]).products)
    ['monthly_commercial_summary']
"""

from typing import Annotated

from pydantic import Field

from dtos.request.abstraction import IRequestDTO


class Refresh(IRequestDTO):  # a misspelled key would refresh nothing and answer 200
    """Validate the list of products requested for a warehouse refresh.

    Attributes:
        products (list[Annotated[str, Field(max_length=64)]]): Product names or definitions involved in the operation.

    Methods:
        None.

    Example:
        >>> from dtos.request.refresh import Refresh
        >>> list(Refresh(products=["monthly_commercial_summary"]).products)
        ['monthly_commercial_summary']
    """
    products: list[Annotated[str, Field(max_length=64)]] = Field(default_factory=list, max_length=32)
