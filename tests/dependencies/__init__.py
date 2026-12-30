"""Expose the public interface of tests.dependencies.

Use this package to group the tests for dependencies.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.dependencies.
    test_injection.py: Test injection behavior.
    test_layer_providers.py: Test layer providers behavior.
    test_nested_fastapi.py: Test nested fastapi behavior.
    test_repository_dependencies.py: Test repository dependencies behavior.

Example:
    None.
"""

from tests.dependencies.abstraction import IDependencyTest

__all__ = ["IDependencyTest"]
