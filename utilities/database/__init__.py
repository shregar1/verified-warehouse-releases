"""Expose the public interface of utilities.database.

Import shared names from utilities.database and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for utilities.database.

Example:
    >>> from utilities.database import IDatabaseUtility
    >>> IDatabaseUtility is not None
    True
"""

from utilities.database.abstraction import IDatabaseUtility

__all__ = ["IDatabaseUtility"]
