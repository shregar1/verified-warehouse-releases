from typing import Final

from constants.abstraction import IConstant


class ExceptionMessage(IConstant):
    BAD_INPUT: Final[str] = "Bad input"
    NOT_FOUND: Final[str] = "Resource not found"
    UNAUTHORIZED: Final[str] = "Authorization required"
    INVALID_CREDENTIALS: Final[str] = "Invalid credentials"
    UNAUTHENTICATED: Final[str] = "Authentication required"
    FORBIDDEN: Final[str] = "Access forbidden"
    METHOD_NOT_ALLOWED: Final[str] = "HTTP method not allowed for requested endpoint"
    CONFLICT: Final[str] = "Resource state conflict"
    VALIDATION_ERROR: Final[str] = "Validation error"
    INTERNAL_SERVER_ERROR: Final[str] = "An internal server error occurred"
    UNSUPPORTED_MEDIA_TYPE: Final[str] = "Unsupported media type in Content-Type header"
    PAYLOAD_TOO_LARGE: Final[str] = "Request payload exceeds maximum allowed size"
    MULTIPART_BOUNDARY_TOO_LONG: Final[str] = "The multipart boundary in Content-Type is too long"
    UNPROCESSABLE_ENTITY: Final[str] = "Unprocessable entity payload"
    TOO_MANY_REQUESTS: Final[str] = "Rate limit exceeded"
    BAD_GATEWAY: Final[str] = "Bad gateway response from upstream server"
    SERVICE_UNAVAILABLE: Final[str] = "Service temporarily unavailable"
    REQUEST_TIMEOUT: Final[str] = "Request timed out"
    DATABASE_TIMEOUT: Final[str] = "Database operation timed out"
    GATEWAY_TIMEOUT: Final[str] = "Gateway timeout"
    CONNECTION_FAILURE: Final[str] = "Upstream connection failure"
    DUPLICATE_KEY: Final[str] = "Duplicate key constraint violation"
    CONSTRAINT_VIOLATION: Final[str] = "Database constraint violation"
    STILL_IN_USE: Final[str] = "Other records still use this one. Delete them first"
    CONCURRENCY_CONFLICT: Final[str] = "Resource modified by another request"
    # The warehouse.
    CONTRACT_FAILED: Final[str] = "A data product failed its contract"
    BUILD_FAILED: Final[str] = "The data products could not be planned or built"
    PUBLICATION_REFUSED: Final[str] = "The release was refused"
    STALE_BASE: Final[str] = "The active release changed while this release was built"
    FENCED: Final[str] = "This coordinator no longer owns the warehouse"
    SQUAD_FORBIDDEN: Final[str] = "Your squad does not own these products"
    FORCE_FORBIDDEN: Final[str] = "A forced rebuild needs an administrator who is not acting through an agent"
    PRODUCT_NOT_FOUND: Final[str] = "Product not found"
    RELEASE_NOT_RETAINED: Final[str] = "Release is not retained"
    RUN_NOT_FOUND: Final[str] = "Run not found"
    RUN_IN_PROGRESS: Final[str] = "Another run is in progress"
    IDEMPOTENCY_MISMATCH: Final[str] = "This request identifier was used for a different request"
    NO_RELEASE: Final[str] = "No release has been published yet"
    WAREHOUSE_BUSY: Final[str] = "The warehouse is busy. Try again later."
    WAREHOUSE_UNAVAILABLE: Final[str] = "The warehouse is not available"
    STARTUP_FAILED: Final[str] = "The warehouse could not start"

    @property
    def entity(self) -> str:
        return "ExceptionMessage"
