"""Expose the public interface of migrations.

Import shared names from migrations and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for migrations.
    accounts.py: Upgrade a local account database in one transaction with foreign keys enabled.
    blocklist.py: Run explicitly with a migration account against Alpha's MongoDB database.
    records.py: Create storage columns atomically. Avoid volatile ALTER defaults during WAL replay.
    warehouse.py: Idempotent schema initialization inside the warehouse owner's transaction.

Example:
    >>> from migrations import IMigration
    >>> IMigration is not None
    True
"""

from migrations.abstraction import IMigration

__all__ = ["IMigration"]
