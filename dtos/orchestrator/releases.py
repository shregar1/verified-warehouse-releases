"""Define releases orchestrator dtos types.

Import ProductInput, RefreshInput, RefreshResult from dtos.orchestrator.releases.

Class:
    ProductInput: Describe the fields carried by ProductInput.
    RefreshInput: Describe the fields carried by RefreshInput.
    RefreshResult: Describe the fields carried by RefreshResult.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.orchestrator.releases import ProductInput
    >>> 'name' in ProductInput.model_fields
    True
"""

from dtos.orchestrator.abstraction import IOrchestratorDTO
from dtos.response.payloads import Release


class ProductInput(IOrchestratorDTO):
    """Describe the fields carried by ProductInput.

    Attributes:
        name (str): Name that identifies the requested item.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.releases import ProductInput
        >>> 'name' in ProductInput.model_fields
        True
    """
    name: str


class RefreshInput(IOrchestratorDTO):
    """Describe the fields carried by RefreshInput.

    Attributes:
        products (tuple[str, ...]): Product names or definitions involved in the operation.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.releases import RefreshInput
        >>> 'products' in RefreshInput.model_fields
        True
    """
    products: tuple[str, ...]


class RefreshResult(IOrchestratorDTO):
    """Describe the fields carried by RefreshResult.

    Attributes:
        release (Release): Published snapshot used for this operation.
        replayed (bool): Replayed.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.releases import RefreshResult
        >>> 'release' in RefreshResult.model_fields
        True
    """
    release: Release
    replayed: bool
