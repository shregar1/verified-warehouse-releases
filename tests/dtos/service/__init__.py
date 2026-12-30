"""Expose the public interface of tests.dtos.service.

Use this package to group the tests for service dtos.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.dtos.service.
    test_issued_token.py: Test issued token behavior.

Example:
    None.
"""

from tests.dtos.service.abstraction import IServiceDTOTest

__all__ = ["IServiceDTOTest"]
