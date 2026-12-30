"""Define the common interface for utilities.warehouse.

Extend IWarehouseUtility when adding implementations to utilities.warehouse.

Class:
    IWarehouseUtility: Define the shared warehouse utility contract.

Method:
    None.

Var:
    None.

Example:
    >>> from utilities.warehouse.abstraction import IWarehouseUtility
    >>> IWarehouseUtility.__name__
    'IWarehouseUtility'
"""

from utilities.abstraction import IUtility


class IWarehouseUtility(IUtility):
    """Define the shared warehouse utility contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from utilities.warehouse.abstraction import IWarehouseUtility
        >>> IWarehouseUtility.__name__
        'IWarehouseUtility'
    """
