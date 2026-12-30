"""Expose the public interface of tests.dtos.orchestrator.

Use this package to group the tests for orchestrator dtos.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.dtos.orchestrator.
    test_logout_input.py: Test logout input behavior.

Example:
    None.
"""

from tests.dtos.orchestrator.abstraction import IOrchestratorDTOTest

__all__ = ["IOrchestratorDTOTest"]
