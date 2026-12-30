"""Expose the public interface of tests.abstractions.

Use this package to group the tests for abstractions.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.abstractions.
    test_layer_inheritance.py: Test layer inheritance behavior.
    test_request_boundaries.py: Test request boundaries behavior.
    test_request_dependencies.py: Test request dependencies behavior.

Example:
    None.
"""

from tests.abstractions.abstraction import IAbstractionTest

__all__ = ["IAbstractionTest"]
