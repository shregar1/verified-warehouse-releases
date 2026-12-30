"""Define the common interface for dtos.request.

Extend IRequestDTO when adding implementations to dtos.request.

Class:
    IRequestDTO: Define the shared request DTO contract.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.request.abstraction import IRequestDTO
    >>> IRequestDTO.__name__
    'IRequestDTO'
"""

from dtos.abstraction import IDTO


class IRequestDTO(IDTO):
    """Define the shared request DTO contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from dtos.request.abstraction import IRequestDTO
        >>> IRequestDTO.__name__
        'IRequestDTO'
    """
