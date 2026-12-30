"""Expose the public interface of configurations.

Import shared names from configurations and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for configurations.
    auth.py: Provide auth configurations operations.
    runtime.py: Provide runtime configurations operations.
    security.py: Local policy loaded once per service start. Invalid configuration stops startup.
    transport.py: Direct TLS for the coordinator. Proxies never establish trust by header.

Example:
    >>> from configurations import IConfiguration
    >>> IConfiguration is not None
    True
"""

from configurations.abstraction import IConfiguration

__all__ = ["IConfiguration"]
