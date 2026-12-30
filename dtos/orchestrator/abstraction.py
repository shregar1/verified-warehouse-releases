"""Define the common interface for dtos.orchestrator.

Extend IOrchestratorDTO when adding implementations to dtos.orchestrator.

Class:
    IOrchestratorDTO: Define the shared orchestrator DTO contract.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.orchestrator.abstraction import IOrchestratorDTO
    >>> IOrchestratorDTO.__name__
    'IOrchestratorDTO'
"""

from dtos.abstraction import IDTO


class IOrchestratorDTO(IDTO):
    """Define the shared orchestrator DTO contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from dtos.orchestrator.abstraction import IOrchestratorDTO
        >>> IOrchestratorDTO.__name__
        'IOrchestratorDTO'
    """
