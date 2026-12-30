"""Single-process origin controls. Never trust client-supplied forwarding headers."""

import asyncio
import logging
import math
import os
import secrets
from collections import deque
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from accounts import Identity
from tracing import request_id, stage

logger = logging.getLogger(__name__)

MAX_BODY = 8192
NO_STORE = {"Cache-Control": "no-store"}


class Budget:
    """Bounded rolling minute, shared across connections and independent of client IP."""

    def __init__(self, limit, clock):
        self.limit = limit
        self.clock = clock
        self.times = deque()
        self.lock = Lock()

    def take(self):
        with self.lock:
            now = self.clock()
            while self.times and self.times[0] <= now - 60:
                self.times.popleft()
            if len(self.times) >= self.limit:
                delay = max(1, math.ceil(60 - (now - self.times[0])))
                raise HTTPException(429, "Rate limit exceeded", headers={"Retry-After": str(delay)})
            self.times.append(now)


def service_tokens(token, operator_token):
    reader = os.fsencode((token or "").strip())
    operator = os.fsencode((operator_token or "").strip())
    if not reader:
        raise ValueError("WAREHOUSE_TOKEN is required even on loopback")
    if secrets.compare_digest(reader, operator):
        raise ValueError("WAREHOUSE_OPERATOR_TOKEN must differ from WAREHOUSE_TOKEN")
    return reader, operator


class Access:
    def __init__(self, app, accounts, tokens, clock):
        self.app = app
        self.accounts = accounts
        self.reader, self.operator = tokens
        self.public = Budget(120, clock)
        self.login = Budget(10, clock)
        self.requests = Budget(300, clock)
        self.lookups = Budget(360, clock)
        self.invalid = Budget(60, clock)

    async def authorize(self, scope, headers):
        route = scope["method"], scope["path"]
        if route == ("GET", "/health"):
            return self.public.take()
        if route == ("POST", "/auth/login"):
            return self.login.take()

        fields = headers.getlist("authorization")
        scheme, _, token = fields[0].encode("latin-1").partition(b" ") if len(fields) == 1 else (b"", b"", b"")
        identity = None
        if scheme.lower() == b"bearer" and token:
            if secrets.compare_digest(token, self.reader):
                identity = Identity(None, "reader")
            elif self.operator and secrets.compare_digest(token, self.operator):
                identity = Identity(None, "operator")
            elif len(token) == 43:
                self.lookups.take()
                identity = await run_in_threadpool(self.accounts.identify, token)
        if not identity:
            self.invalid.take()
            raise HTTPException(401, "A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"})
        self.requests.take()
        if identity.role != "operator" and scope["method"] != "GET" and route != ("POST", "/auth/logout"):
            raise HTTPException(403, "Operator access required")
        scope.setdefault("state", {})["identity"] = identity

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        rid = uuid4().hex
        reset = request_id.set(rid)
        scope.setdefault("state", {})["request_id"] = rid
        started = monotonic()
        status = None

        async def private(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers.update(NO_STORE)
                headers["X-Request-ID"] = rid
            await send(message)

        try:
            await self.dispatch(scope, receive, private)
        except Exception as error:
            logger.error("request failed error=%s", type(error).__name__)
            status = status or 500
            raise
        finally:
            try:
                route = getattr(scope.get("route"), "path", None)
                if not route:
                    route = scope["path"] if scope["path"] in ("/refresh", "/release", "/health", "/docs",
                            "/products", "/openapi.json", "/auth/me", "/auth/users", "/auth/login", "/auth/logout") else "-"
                logger.info("method=%s route=%s status=%s elapsed_ms=%.1f", scope["method"], route,
                            status, (monotonic() - started) * 1000)
            finally:
                request_id.reset(reset)

    async def dispatch(self, scope, receive, private):
        headers = Headers(scope=scope)
        try:
            with stage(logger, "authorize"):
                await self.authorize(scope, headers)
            lengths = headers.getlist("content-length") or ["0"]
            if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                raise HTTPException(400, "Invalid content length")
            if len(lengths[0]) > 10 or int(lengths[0]) > MAX_BODY:
                raise HTTPException(413, "Request too large")
        except HTTPException as error:
            response = JSONResponse({"detail": error.detail}, error.status_code,
                                    headers={"Connection": "close", **(error.headers or {})})
            return await response(scope, receive, private)

        # Count actual bytes too, including requests sent without Content-Length.
        remaining = MAX_BODY
        deadline = asyncio.get_running_loop().time() + 10

        async def bounded_receive():
            nonlocal remaining
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                raise HTTPException(408, "Request timed out", headers={"Connection": "close"}) from None
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "Request too large", headers={"Connection": "close"})
            return message

        with stage(logging.getLogger("server"), "api"):
            await self.app(scope, bounded_receive, private)
