"""Expose the public interface of tests.constants.warehouse.

Use this package to group the tests for warehouse constants.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.constants.warehouse.
    test_definitions.py: Test definitions behavior.

Example:
    None.
"""

from tests.constants.warehouse.abstraction import IWarehouseConstantTest

__all__ = ["IWarehouseConstantTest"]
