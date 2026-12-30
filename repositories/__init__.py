"""Expose the public interface of repositories.

Import shared names from repositories and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for repositories.
    accounts.py: SQLite operations. Credential verification runs outside a write transaction.
    record.py: Shared storage metadata for quotas and blocklist documents.
    security.py: Optional distributed controls. Keep all external I/O off the ASGI loop.

Example:
    >>> from repositories import IRepository
    >>> IRepository is not None
    True
"""

from repositories.abstraction import IRepository

__all__ = ["IRepository"]
