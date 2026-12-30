"""Expose the public interface of constants.warehouse.

Import shared names from constants.warehouse and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for constants.warehouse.
    definitions.py: Declare definitions warehouse constants values.
    product.py: Compatibility view of the default product repository.

Example:
    >>> from constants.warehouse import IWarehouseConstant
    >>> IWarehouseConstant is not None
    True
"""

from constants.warehouse.abstraction import IWarehouseConstant

__all__ = ["IWarehouseConstant"]
