"""Expose the public interface of middlewares.

Import shared names from middlewares and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for middlewares.
    access.py: Single-process origin controls. Never trust client-supplied forwarding headers.
    compression.py: Negotiate buffered warehouse response compression.
    security.py: Shared HTTP safeguards for the API and paired Swagger client.

Example:
    >>> from middlewares import IMiddleware
    >>> IMiddleware is not None
    True
"""

from middlewares.abstraction import IMiddleware

__all__ = ["IMiddleware"]
