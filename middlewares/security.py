"""Shared HTTP safeguards for the API and paired Swagger client."""

from fastapi import HTTPException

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
        raise HTTPException(400, "Invalid path")
    if any(h in headers for h in ("x-agent", "x-agent-key", "x-mcp-key")):
        raise HTTPException(403, "Agent access disabled")
    lengths = headers.getlist("content-length")
    encodings = [value.strip().lower() for value in headers.getlist("transfer-encoding")]
    if encodings and (lengths or encodings != ["chunked"]):
        raise HTTPException(400, "Invalid request framing")
    if lengths:
        value = lengths[0]
        if len(lengths) != 1 or not value.isascii() or not value.isdigit():
            raise HTTPException(400, "Invalid content length")
        if len(value) > 10 or int(value) > limit:
            raise HTTPException(413, "Request too large")
    if len(headers.getlist("host")) != 1 or len(headers.getlist("authorization")) > 1:
        raise HTTPException(400, "Invalid request headers")
