"""Define the common interface for constants.warehouse.

Extend IWarehouseConstant when adding implementations to constants.warehouse.

Class:
    IWarehouseConstant: Define the shared warehouse constant contract.

Method:
    None.

Var:
    None.

Example:
    >>> from constants.warehouse.abstraction import IWarehouseConstant
    >>> IWarehouseConstant.__name__
    'IWarehouseConstant'
"""

from constants.abstraction import IConstant


class IWarehouseConstant(IConstant):
    """Define the shared warehouse constant contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from constants.warehouse.abstraction import IWarehouseConstant
        >>> IWarehouseConstant.__name__
        'IWarehouseConstant'
    """
