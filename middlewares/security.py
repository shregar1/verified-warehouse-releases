"""Shared HTTP safeguards for the API and paired Swagger client."""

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
    if scope["scheme"] == "https":
        return {**SECURITY, "Strict-Transport-Security": "max-age=31536000; includeSubDomains"}
    return SECURITY.copy()


def validate_transport(scope, headers, limit):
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
