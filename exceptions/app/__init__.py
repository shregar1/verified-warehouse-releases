"""Expected application failures. No transport dependencies.

Import shared names from exceptions.app and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for exceptions.app.
    warehouse.py: Define warehouse app exceptions types.

Example:
    >>> from exceptions.app import ApplicationError
    >>> ApplicationError is not None
    True
"""

from exceptions.app.abstraction import IAppException


class ApplicationError(RuntimeError, IAppException):
    """Report a application failure.

    Attributes:
        key (str): Lookup key for the requested entry.
        retry_after (int | None): Retry after.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ApplicationError
        >>> from inspect import signature
        >>> 'message' in signature(ApplicationError).parameters
        True
    """
    key = "APPLICATION_ERROR"

    def __init__(self, message=None, *, retry_after: int | None = None):
        """Initialize ApplicationError with message, retry_after.

        Args:
            message (Any): Message associated with the operation.
            retry_after (int | None): Retry after.

        Returns:
            None.

        Raises:
            None.
        """
        self.retry_after = retry_after
        super().__init__(message or self.key)


class ReleaseUnavailable(ApplicationError):
    """Define release unavailable behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ReleaseUnavailable
        >>> ReleaseUnavailable.__name__
        'ReleaseUnavailable'
    """
    key = "RELEASE_UNAVAILABLE"


class UnknownProduct(ApplicationError):
    """Define unknown product behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import UnknownProduct
        >>> UnknownProduct.__name__
        'UnknownProduct'
    """
    key = "UNKNOWN_PRODUCT"


class ProductUnavailable(ApplicationError):
    """Define product unavailable behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ProductUnavailable
        >>> ProductUnavailable.__name__
        'ProductUnavailable'
    """
    key = "PRODUCT_UNAVAILABLE"


class InvalidProducts(ApplicationError):
    """Define invalid products behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import InvalidProducts
        >>> InvalidProducts.__name__
        'InvalidProducts'
    """
    key = "INVALID_PRODUCTS"


class ReplayInProgress(ApplicationError):
    """Define replay in progress behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ReplayInProgress
        >>> ReplayInProgress.__name__
        'ReplayInProgress'
    """
    key = "IDEMPOTENCY_IN_PROGRESS"


class ReplayMismatch(ApplicationError):
    """Define replay mismatch behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ReplayMismatch
        >>> ReplayMismatch.__name__
        'ReplayMismatch'
    """
    key = "IDEMPOTENCY_PAYLOAD_MISMATCH"


class RefreshBusy(ApplicationError):
    """Define refresh busy behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import RefreshBusy
        >>> RefreshBusy.__name__
        'RefreshBusy'
    """
    key = "REFRESH_BUSY"


class ReleaseChanged(ApplicationError):
    """Define release changed behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ReleaseChanged
        >>> ReleaseChanged.__name__
        'ReleaseChanged'
    """
    key = "RELEASE_CHANGED"


class RefreshFailed(ApplicationError):
    """Define refresh failed behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import RefreshFailed
        >>> RefreshFailed.__name__
        'RefreshFailed'
    """
    key = "REFRESH_FAILED"


class HashBusy(ApplicationError):
    """Define hash busy behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import HashBusy
        >>> HashBusy.__name__
        'HashBusy'
    """
    key = "HASH_BUSY"


class DuplicateUsername(ApplicationError):
    """Define duplicate username behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import DuplicateUsername
        >>> DuplicateUsername.__name__
        'DuplicateUsername'
    """
    key = "DUPLICATE_USERNAME"


class InvalidCredentials(ApplicationError):
    """Define invalid credentials behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import InvalidCredentials
        >>> InvalidCredentials.__name__
        'InvalidCredentials'
    """
    key = "INVALID_CREDENTIALS"


class SelfRemoval(ApplicationError):
    """Define self removal behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import SelfRemoval
        >>> SelfRemoval.__name__
        'SelfRemoval'
    """
    key = "SELF_REMOVAL"


class UserNotFound(ApplicationError):
    """Define user not found behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import UserNotFound
        >>> UserNotFound.__name__
        'UserNotFound'
    """
    key = "USER_NOT_FOUND"


class SessionRequired(ApplicationError):
    """Define session required behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import SessionRequired
        >>> SessionRequired.__name__
        'SessionRequired'
    """
    key = "SESSION_REQUIRED"


class InvalidEnvelope(ApplicationError):
    """Define invalid envelope behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import InvalidEnvelope
        >>> InvalidEnvelope.__name__
        'InvalidEnvelope'
    """
    key = "INVALID_ENVELOPE"


class SecurityUnavailable(ApplicationError):
    """Define security unavailable behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import SecurityUnavailable
        >>> SecurityUnavailable.__name__
        'SecurityUnavailable'
    """
    key = "SECURITY_UNAVAILABLE"


class AccessDenied(ApplicationError):
    """Define access denied behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import AccessDenied
        >>> AccessDenied.__name__
        'AccessDenied'
    """
    key = "ACCESS_DENIED"


class ServerBusy(ApplicationError):
    """Report that the application has no free HTTP request slots.

    Attributes:
        key (str): Stable error key returned to clients.

    Methods:
        None.

    Example:
        >>> from exceptions.app import ServerBusy
        >>> ServerBusy.key
        'SERVER_BUSY'
    """
    key = "SERVER_BUSY"


class RateLimited(ApplicationError):
    """Define rate limited behavior for ApplicationError.

    Attributes:
        key (str): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.app import RateLimited
        >>> RateLimited.__name__
        'RateLimited'
    """
    key = "RATE_LIMITED"


__all__ = [
    "IAppException",
    "ApplicationError",
    "ReleaseUnavailable",
    "UnknownProduct",
    "ProductUnavailable",
    "InvalidProducts",
    "ReplayInProgress",
    "ReplayMismatch",
    "RefreshBusy",
    "ReleaseChanged",
    "RefreshFailed",
    "HashBusy",
    "DuplicateUsername",
    "InvalidCredentials",
    "SelfRemoval",
    "UserNotFound",
    "SessionRequired",
    "InvalidEnvelope",
    "SecurityUnavailable",
    "AccessDenied",
    "ServerBusy",
    "RateLimited",
]
