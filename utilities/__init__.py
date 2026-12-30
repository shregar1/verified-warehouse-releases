"""Expose the public interface of utilities.

Import shared names from utilities and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for utilities.
    budget.py: Define budget utilities types.
    hmac.py: Issue and verify opaque device credentials independently of bearer authentication.
    log_identity.py: Process-scoped correlation. Deliberately rotate the key on restart.
    operational_logs.py: One writer per log. The supervisor and worker rotate independently.
    privacy.py: Last check on controller results. The login operation issues one bearer token.
    tracing.py: Shared request logging for standard Python loggers.

Example:
    >>> from utilities import IUtility
    >>> IUtility is not None
    True
"""

from utilities.abstraction import IUtility

__all__ = ["IUtility"]
