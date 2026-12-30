"""Expose the public interface of tests.dtos.repository.

Use this package to group the tests for repository dtos.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.dtos.repository.
    test_insert_user.py: Test insert user behavior.

Example:
    None.
"""

from tests.dtos.repository.abstraction import IRepositoryDTOTest

__all__ = ["IRepositoryDTOTest"]
