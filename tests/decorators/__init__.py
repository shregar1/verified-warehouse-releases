"""Expose the public interface of tests.decorators.

Use this package to group the tests for decorators.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.decorators.
    test_route_policy.py: Test route policy behavior.

Example:
    None.
"""

from tests.decorators.abstraction import IDecoratorTest

__all__ = ["IDecoratorTest"]
