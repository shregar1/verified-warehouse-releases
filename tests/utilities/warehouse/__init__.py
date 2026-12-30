"""Expose the public interface of tests.utilities.warehouse.

Use this package to group the tests for warehouse utilities.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.utilities.warehouse.
    test_dependency_levels.py: Test dependency levels behavior.

Example:
    None.
"""

from tests.utilities.warehouse.abstraction import IWarehouseUtilityTest

__all__ = ["IWarehouseUtilityTest"]
