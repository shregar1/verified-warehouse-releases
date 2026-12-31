"""Expose the public interface of tests.configurations.

Use this package to group the tests for configurations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.configurations.
    test_concurrency.py: Test request and connection limits.
    test_origin_policy.py: Test origin policy behavior.

Example:
    None.
"""

from tests.configurations.abstraction import IConfigurationTest

__all__ = ["IConfigurationTest"]
