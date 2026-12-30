"""Define the common interface for repositories.

Extend IRepository when adding implementations to repositories.

Class:
    IRepository: Define the shared repository contract.

Method:
    None.

Var:
    None.

Example:
    >>> from repositories.abstraction import IRepository
    >>> IRepository.__name__
    'IRepository'
"""

from abstractions.repository import RepositoryLayer


class IRepository(RepositoryLayer):
    """Define the shared repository contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from repositories.abstraction import IRepository
        >>> IRepository.__name__
        'IRepository'
    """
