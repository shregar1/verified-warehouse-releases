"""Expected application failures. No transport dependencies."""

from exceptions.app.abstraction import IAppException


class ApplicationError(RuntimeError, IAppException):
    key = "APPLICATION_ERROR"

    def __init__(self, message=None, *, retry_after: int | None = None):
        self.retry_after = retry_after
        super().__init__(message or self.key)


class ReleaseUnavailable(ApplicationError):
    key = "RELEASE_UNAVAILABLE"


class UnknownProduct(ApplicationError):
    key = "UNKNOWN_PRODUCT"


class ProductUnavailable(ApplicationError):
    key = "PRODUCT_UNAVAILABLE"


class InvalidProducts(ApplicationError):
    key = "INVALID_PRODUCTS"


class ReplayInProgress(ApplicationError):
    key = "IDEMPOTENCY_IN_PROGRESS"


class ReplayMismatch(ApplicationError):
    key = "IDEMPOTENCY_PAYLOAD_MISMATCH"


class RefreshBusy(ApplicationError):
    key = "REFRESH_BUSY"


class ReleaseChanged(ApplicationError):
    key = "RELEASE_CHANGED"


class RefreshFailed(ApplicationError):
    key = "REFRESH_FAILED"


class HashBusy(ApplicationError):
    key = "HASH_BUSY"


class DuplicateUsername(ApplicationError):
    key = "DUPLICATE_USERNAME"


class InvalidCredentials(ApplicationError):
    key = "INVALID_CREDENTIALS"


class SelfRemoval(ApplicationError):
    key = "SELF_REMOVAL"


class UserNotFound(ApplicationError):
    key = "USER_NOT_FOUND"


class SessionRequired(ApplicationError):
    key = "SESSION_REQUIRED"


class InvalidEnvelope(ApplicationError):
    key = "INVALID_ENVELOPE"


class SecurityUnavailable(ApplicationError):
    key = "SECURITY_UNAVAILABLE"


class AccessDenied(ApplicationError):
    key = "ACCESS_DENIED"


class RateLimited(ApplicationError):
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
    "RateLimited",
]
