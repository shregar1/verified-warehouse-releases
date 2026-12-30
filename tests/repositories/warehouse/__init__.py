"""Expose the public interface of tests.repositories.warehouse.

Use this package to group the tests for warehouse repositories.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.repositories.warehouse.
    test_release_repository.py: Test release repository behavior.
    test_transaction.py: Test transaction behavior.

Example:
    None.
"""

from tests.repositories.warehouse.abstraction import IWarehouseRepositoryTest

__all__ = ["IWarehouseRepositoryTest"]
