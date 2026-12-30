"""Define warehouse app exceptions types.

Import ContractError, PublicationError, StaleRelease from exceptions.app.warehouse.

Class:
    ContractError: Report a contract failure.
    PublicationError: Report a publication failure.
    StaleRelease: Define stale release behavior for PublicationError.

Method:
    None.

Var:
    None.

Example:
    >>> from exceptions.app.warehouse import ContractError
    >>> ContractError.__name__
    'ContractError'
"""

from exceptions.app import ApplicationError


class ContractError(ApplicationError):
    """Report a contract failure.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app.warehouse import ContractError
        >>> ContractError.__name__
        'ContractError'
    """
    key = "CONTRACT_ERROR"


class PublicationError(ApplicationError):
    """Report a publication failure.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app.warehouse import PublicationError
        >>> PublicationError.__name__
        'PublicationError'
    """
    key = "PUBLICATION_ERROR"


class StaleRelease(PublicationError):
    """Define stale release behavior for PublicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app.warehouse import StaleRelease
        >>> StaleRelease.__name__
        'StaleRelease'
    """
    key = "STALE_RELEASE"
