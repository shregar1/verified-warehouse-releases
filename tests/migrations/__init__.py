"""Expose the public interface of tests.migrations.

Use this package to group the tests for migrations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for tests.migrations.
    test_blocklist.py: Test blocklist behavior.
    test_records.py: Test records behavior.

Example:
    None.
"""

from tests.migrations.abstraction import IMigrationTest

__all__ = ["IMigrationTest"]
