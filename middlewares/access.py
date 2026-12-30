"""Single-process origin controls. Never trust client-supplied forwarding headers."""

import asyncio
import logging
import secrets
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from decorators.access import Role
from middlewares.security import security_headers, validate_transport
from models.identity import Identity
from utilities.budget import Budget, PrincipalBudget
from utilities.tracing import request_id, stage

logger = logging.getLogger("access")

MAX_BODY = 8192
NO_STORE = {"Cache-Control": "no-store"}


class Access:
    def __init__(self, app, accounts, tokens, clock, routes, policy):
        self.routes = routes
        self.policy = policy
        self.app = app
        self.accounts = accounts
        self.reader, self.operator = tokens
        self.public = Budget(120, clock)
        self.login = Budget(10, clock)
        self.requests = PrincipalBudget(clock)
        self.lookups = Budget(360, clock)
        self.invalid = Budget(60, clock)

    async def authorize(self, scope, headers):
        peer = (scope.get("client") or ("",))[0]
        if not self.policy.permits(peer):
            raise HTTPException(403, "Access denied")
        role = self.routes.required(scope["method"], scope["path"])
        if role is Role.PUBLIC:
            return (self.login if scope["method"] == "POST" else self.public).take()

        fields = headers.getlist("authorization")
        scheme, _, token = (
            fields[0].encode("latin-1").partition(b" ") if len(fields) == 1 else (b"", b"", b"")
        )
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
            raise HTTPException(
                401, "A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
            )
        self.requests.take(peer, identity.username)
        if identity.username in self.policy.blocked_users:
            raise HTTPException(403, "Access denied")
        scope["state"]["identity"] = identity
        if role is Role.OPERATOR and identity.role != "operator":
            raise HTTPException(403, "Operator access required")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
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
                headers.update(security_headers(scope))
                headers["X-Response-Time"] = f"{(monotonic() - started) * 1000:.1f}ms"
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
                    route = (
                        scope["path"]
                        if scope["path"]
                        in (
                            "/refresh",
                            "/release",
                            "/health",
                            "/docs",
                            "/products",
                            "/openapi.json",
                            "/auth/me",
                            "/auth/users",
                            "/auth/login",
                            "/auth/logout",
                        )
                        else "-"
                    )
                identity = scope["state"].get("identity")
                logger.info(
                    "actor=%s role=%s method=%s route=%s status=%s elapsed_ms=%.1f",
                    (identity.username or "service") if identity else "anonymous",
                    identity.role if identity else "-",
                    scope["method"],
                    route,
                    status,
                    (monotonic() - started) * 1000,
                )
            finally:
                request_id.reset(reset)

    async def dispatch(self, scope, receive, private):
        headers = Headers(scope=scope)
        try:
            validate_transport(scope, headers, MAX_BODY)
            with stage(logger, "authorize"):
                await self.authorize(scope, headers)
        except HTTPException as error:
            response = JSONResponse(
                {"detail": error.detail},
                error.status_code,
                headers={"Connection": "close", **(error.headers or {})},
            )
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
