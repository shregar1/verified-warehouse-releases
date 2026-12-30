"""Expose the public interface of tests.models.

Use this package to group the tests for models.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.models.
    test_product.py: Test product behavior.
    test_record.py: Test record behavior.

Example:
    None.
"""

from tests.models.abstraction import IModelTest

__all__ = ["IModelTest"]
