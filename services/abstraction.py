"""Define the common interface for services.

Extend IService when adding implementations to services.

Class:
    IService: Define the shared service contract.

Method:
    None.

Var:
    None.

Example:
    >>> from services.abstraction import IService
    >>> IService.__name__
    'IService'
"""

from abstractions.service import ServiceLayer


class IService(ServiceLayer):
    """Define the shared service contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from services.abstraction import IService
        >>> IService.__name__
        'IService'
    """
