"""Define the common interface for dtos.repository.

Extend IRepositoryDTO when adding implementations to dtos.repository.

Class:
    IRepositoryDTO: Define the shared repository DTO contract.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.repository.abstraction import IRepositoryDTO
    >>> IRepositoryDTO.__name__
    'IRepositoryDTO'
"""

from dtos.abstraction import IDTO


class IRepositoryDTO(IDTO):
    """Define the shared repository DTO contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from dtos.repository.abstraction import IRepositoryDTO
        >>> IRepositoryDTO.__name__
        'IRepositoryDTO'
    """
