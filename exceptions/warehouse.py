"""Compatibility imports for warehouse callers.

This module supports the warehouse exceptions package.

Class:
    None.

Method:
    None.

Var:
    None.

Example:
    >>> from exceptions.warehouse import ContractError
    >>> ContractError is not None
    True
"""
from exceptions.app.warehouse import ContractError, PublicationError, StaleRelease

__all__ = ["ContractError", "PublicationError", "StaleRelease"]
