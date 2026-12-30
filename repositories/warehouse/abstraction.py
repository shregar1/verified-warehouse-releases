"""Define the common interface for repositories.warehouse.

Extend IWarehouseRepository when adding implementations to repositories.warehouse.

Class:
    IWarehouseRepository: Define the shared warehouse repository contract.

Method:
    None.

Var:
    None.

Example:
    >>> from repositories.warehouse.abstraction import IWarehouseRepository
    >>> IWarehouseRepository.__name__
    'IWarehouseRepository'
"""

from repositories.abstraction import IRepository


class IWarehouseRepository(IRepository):
    """Define the shared warehouse repository contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from repositories.warehouse.abstraction import IWarehouseRepository
        >>> IWarehouseRepository.__name__
        'IWarehouseRepository'
    """
