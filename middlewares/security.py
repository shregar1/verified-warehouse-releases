"""Shared HTTP safeguards for the API and paired Swagger client.

Import security_headers, validate_transport, SECURITY from middlewares.security. Install the middleware through the application middleware factory.

Class:
    None.

Method:
    security_headers(scope) (Any | dict): Build defensive response headers for the selected transport.
    retry_headers(scope) (dict): Reuse only safe bodyless HTTP/1.1 reads after a retryable denial.
    validate_transport(scope, headers, limit) (None): Validate the request transport and framing before handing off the body.

Var:
    SECURITY (dict): Named value for security.

Example:
    >>> from middlewares.security import security_headers
    >>> from inspect import signature
    >>> 'scope' in signature(security_headers).parameters
    True
"""

import re
from urllib.parse import unquote_plus

from fastapi import HTTPException

from dependencies.exception import ExceptionDependency

SECURITY = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


def security_headers(scope):
    """Build defensive response headers for the selected transport.

    Args:
        scope (Any): Context shared for this operation.

    Returns:
        Any | dict: Security headers result.

    Raises:
        None.
    """
    if scope["scheme"] == "https":
        return {**SECURITY, "Strict-Transport-Security": "max-age=31536000; includeSubDomains"}
    return SECURITY.copy()


def retry_headers(scope):
    """Reuse only safe bodyless HTTP/1.1 reads after a retryable denial.

    Args:
        scope (dict): HTTP request including raw ASGI headers.

    Returns:
        dict: Connection policy for a response sent before consuming the request body.

    Raises:
        None.
    """
    if scope["method"] == "GET" and scope.get("http_version") == "1.1":
        for name, value in scope["headers"]:
            if name in (b"content-length", b"transfer-encoding", b"expect", b"upgrade"):
                break
            if name == b"connection" and value.lower().strip() != b"keep-alive":
                break
        else:
            scope["state"]["pause_retries"] = True
            return {}
    return {"Connection": "close"}


def validate_transport(scope, headers, limit):
    """Validate the request transport and framing before handing off the body.

    Args:
        scope (Any): Context shared for this operation.
        headers (Mapping): Header values for the exchange.
        limit (int): Upper bound enforced by the operation.

    Returns:
        None.

    Raises:
        HTTPException: The operation reports HTTP exception. When encodings and (lengths or encodings != ['chunked']) evaluates to true. When len(value) > 10 or int(value) > limit evaluates to true.
    """
    if any(ord(char) < 32 or ord(char) == 127 for char in scope["path"]):
        raise ExceptionDependency.create(HTTPException, 400, "Invalid path")
    if any(h in headers for h in ("x-agent", "x-agent-key", "x-mcp-key")):
        raise ExceptionDependency.create(HTTPException, 403, "Agent access disabled")
    query = unquote_plus(scope.get("query_string", b"").decode("latin1"))
    if re.search(
        r"<script|javascript:|onload=|onerror=|<iframe|<img|union\s+select|(?:drop|alter)\s+table|delete\s+from|--|/\*",
        query,
        re.I,
    ):
        raise ExceptionDependency.create(HTTPException, 422, "Invalid query")
    lengths = headers.getlist("content-length")
    encodings = [value.strip().lower() for value in headers.getlist("transfer-encoding")]
    if encodings and (lengths or encodings != ["chunked"]):
        raise ExceptionDependency.create(HTTPException, 400, "Invalid request framing")
    if len(headers.getlist("x-device-id")) > 1 or len(headers.get("x-device-id", "")) > 128:
        raise ExceptionDependency.create(HTTPException, 400, "Invalid device header")
    if lengths:
        value = lengths[0]
        if len(lengths) != 1 or not value.isascii() or not value.isdigit():
            raise ExceptionDependency.create(HTTPException, 400, "Invalid content length")
        if len(value) > 10 or int(value) > limit:
            raise ExceptionDependency.create(HTTPException, 413, "Request too large")
    if len(headers.getlist("host")) != 1 or len(headers.getlist("authorization")) > 1:
        raise ExceptionDependency.create(HTTPException, 400, "Invalid request headers")
