"""Expose the public interface of repositories.warehouse.

Import shared names from repositories.warehouse and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for repositories.warehouse.
    catalog.py: DuckDB statements. The warehouse service holds the publication lock across repository transactions.
    database.py: Own the DuckDB connection and create cursors for individual transactions.
    product.py: Manage persistence for product records.
    reader.py: Read product samples and counts from one pinned warehouse release.
    recovery.py: Offline recovery checks and session-free SQLite backup.

Example:
    >>> from repositories.warehouse import IWarehouseRepository
    >>> IWarehouseRepository is not None
    True
"""

from repositories.warehouse.abstraction import IWarehouseRepository

__all__ = ["IWarehouseRepository"]
