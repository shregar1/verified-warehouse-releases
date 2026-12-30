"""Expose the public interface of services.

Import shared names from services and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for services.
    accounts.py: Local accounts and revocable bearer sessions.
    credentials.py: Pinned JWT verification and Lattice-compatible encrypted JSON requests.
    releases.py: Admit refreshes, track replay claims and serve pinned warehouse reads.
    security.py: Apply shared access policy through the configured security stores.
    verification.py: Provide verification services operations.
    warehouse.py: Local warehouse, verified artifact catalog, and atomic release coordinator.

Example:
    >>> from services import IService
    >>> IService is not None
    True
"""

from services.abstraction import IService

__all__ = ["IService"]
