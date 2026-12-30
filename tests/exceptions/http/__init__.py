"""Expose the public interface of tests.exceptions.http.

Use this package to group the tests for http exceptions.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.exceptions.http.
    test_controller_error.py: Test controller error behavior.

Example:
    None.
"""

from tests.exceptions.http.abstraction import IHTTPExceptionTest

__all__ = ["IHTTPExceptionTest"]
