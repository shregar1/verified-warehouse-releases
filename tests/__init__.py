"""Expose the public interface of tests.

Run the package with the repository test runner to exercise the application layers.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.

Example:
    None.
"""

from tests.abstraction import ITest

__all__ = ["ITest"]
