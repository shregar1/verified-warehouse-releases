"""Define the common interface for dtos.response.

Extend IResponseDTO when adding implementations to dtos.response.

Class:
    IResponseDTO: Response models serialize the public camel-case aliases.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.response.abstraction import IResponseDTO
    >>> IResponseDTO.__name__
    'IResponseDTO'
"""

from dtos.abstraction import IDTO


class IResponseDTO(IDTO):
    """Response models serialize the public camel-case aliases.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from dtos.response.abstraction import IResponseDTO
        >>> IResponseDTO.__name__
        'IResponseDTO'
    """
