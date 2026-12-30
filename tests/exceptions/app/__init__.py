"""Expose the public interface of tests.exceptions.app.

Use this package to group the tests for app exceptions.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.exceptions.app.
    test_application_error.py: Test application error behavior.

Example:
    None.
"""

from tests.exceptions.app.abstraction import IAppExceptionTest

__all__ = ["IAppExceptionTest"]
