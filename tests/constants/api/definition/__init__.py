"""Expose the public interface of tests.constants.api.definition.

Use this package to group the tests for definition constants.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.constants.api.definition.
    test_api_definition.py: Test api definition behavior.

Example:
    None.
"""

from tests.constants.api.definition.abstraction import IDefinitionAPIConstantTest

__all__ = ["IDefinitionAPIConstantTest"]
