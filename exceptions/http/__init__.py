"""Translate domain errors into the API contract at the controller boundary.

Import shared names from exceptions.http and use the modules below for their implementations.

File:
    __init__.py: Expose the package interface.
    abstraction.py: Define the common interface for exceptions.http.

Example:
    >>> from exceptions.http import ControllerError
    >>> ControllerError is not None
    True
"""

from fastapi import HTTPException

from exceptions import app
from exceptions.http.abstraction import IHTTPException

RESPONSES = {
    app.ReleaseUnavailable: (503, "Release unavailable"),
    app.UnknownProduct: (404, "Unknown product"),
    app.ProductUnavailable: (404, "Product unavailable"),
    app.InvalidProducts: (422, "Unknown products"),
    app.ReplayInProgress: (
        409,
        "This refresh is still running, retry with the same key",
    ),
    app.ReplayMismatch: (409, "This key was already used with a different payload"),
    app.RefreshBusy: (409, "Another refresh is running"),
    app.ReleaseChanged: (409, "Release changed, retry refresh"),
    app.RefreshFailed: (500, "Refresh failed"),
    app.HashBusy: (429, "Try again later"),
    app.DuplicateUsername: (409, "Username already exists"),
    app.InvalidCredentials: (401, "Invalid credentials"),
    app.SelfRemoval: (409, "Cannot remove your own account"),
    app.UserNotFound: (404, "User not found"),
    app.SessionRequired: (400, "A user session is required"),
    app.InvalidEnvelope: (400, "Invalid encrypted request"),
    app.SecurityUnavailable: (503, "Security service unavailable"),
    app.AccessDenied: (403, "Access denied"),
    app.RateLimited: (429, "Rate limit exceeded"),
    app.ServerBusy: (503, "All request slots are busy"),
}


class ControllerError(HTTPException, IHTTPException):
    """Report a controller failure.

    Attributes:
        key (Any): Lookup key for the requested entry.

    Methods:
        None.

    Example:
        >>> from exceptions.http import ControllerError
        >>> from inspect import signature
        >>> 'error' in signature(ControllerError).parameters
        True
    """

    def __init__(self, error: app.ApplicationError):
        """Initialize ControllerError with error.

        Args:
            error (app.ApplicationError): Failure to report or translate.

        Returns:
            None.

        Raises:
            None.
        """
        status, message = RESPONSES.get(type(error), (500, "Internal server error"))
        headers = {"Retry-After": str(error.retry_after)} if error.retry_after else None
        self.key = error.key
        super().__init__(status, message, headers)


__all__ = ["IHTTPException", "ControllerError"]
