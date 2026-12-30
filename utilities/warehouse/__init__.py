"""Expose the public interface of utilities.warehouse.

Import shared names from utilities.warehouse and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for utilities.warehouse.
    plan.py: Provide plan warehouse utilities operations.

Example:
    >>> from utilities.warehouse import IWarehouseUtility
    >>> IWarehouseUtility is not None
    True
"""

from utilities.warehouse.abstraction import IWarehouseUtility

__all__ = ["IWarehouseUtility"]
