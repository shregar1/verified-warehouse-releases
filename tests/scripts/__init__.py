"""Expose the public interface of tests.scripts.

Use this package to group the tests for scripts.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.scripts.
    test_check_docstrings.py: Check source documentation inventories and diagnostics.
    test_adversarial.py: Test adversarial behavior.
    test_demo.py: Test demo behavior.
    test_import_order.py: Test import order behavior.
    test_launch_agent.py: Test launch agent behavior.
    test_operations.py: Test operations behavior.
    test_probe.py: Test probe behavior.
    test_simulation.py: Test simulation behavior.
    test_swagger.py: Test swagger behavior.
    test_watchdog.py: Test watchdog behavior.

Example:
    None.
"""

from tests.scripts.abstraction import IScriptTest

__all__ = ["IScriptTest"]
