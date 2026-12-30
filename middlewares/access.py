"""Single-process origin controls. Never trust client-supplied forwarding headers."""
import asyncio
import logging
import secrets
from time import monotonic

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from abstractions.abstraction import actor, request_fields, request_id
from abstractions.dependency import dependency_scope
from controllers.responses import failure
from decorators.access import Role
from dtos.middleware.request_context import PostRequestContext
from exceptions.app import ApplicationError
from middlewares.abstraction import IMiddleware
from middlewares.security import security_headers, validate_transport
from utilities.budget import Budget, PrincipalBudget
from utilities.tracing import stage

logger = logging.getLogger("access")

MAX_BODY = 8192
NO_STORE = {"Cache-Control": "no-store"}


class Access(IMiddleware):
    def __init__(self, app, accounts, tokens, clock, routes, policy, credentials, security):
        self.credentials = credentials
        self.security = security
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
        # Alpha has no authenticated agent gateway. Never downgrade an agent to a bearer client.
        if any(key in headers for key in ("x-agent", "x-agent-key", "x-mcp-key")):
            raise HTTPException(403, "Agent access is disabled")
        role = self.routes.required(scope["method"], scope["path"])
        if self.security.limits_enabled:
            if role is Role.PUBLIC:
                login = scope["method"] == "POST"
                await run_in_threadpool(
                    self.security.charge, "login" if login else "public", 10 if login else 120
                )
            else:
                await run_in_threadpool(self.security.charge, "peer:" + peer, 360)
        if self.security.blocks_enabled:
            subjects = {"ip": peer}
            if "x-device-id" in headers:
                subjects["device"] = headers["x-device-id"]
            await run_in_threadpool(self.security.check, **subjects)
        if role is Role.PUBLIC:
            return (self.login if scope["method"] == "POST" else self.public).take()

        fields = headers.getlist("authorization")
        scheme, _, token = (
            fields[0].encode("latin-1").partition(b" ") if len(fields) == 1 else (b"", b"", b"")
        )
        identity = None
        if scheme.lower() == b"bearer" and token:
            if secrets.compare_digest(token, self.reader):
                identity = self.accounts.service_identity("reader")
            elif self.operator and secrets.compare_digest(token, self.operator):
                identity = self.accounts.service_identity("operator")
            elif len(token) == 43:
                self.lookups.take()
                identity = await run_in_threadpool(self.accounts.identify, token)
            elif self.credentials.public_key and len(token) <= 8192 and token.count(b".") == 2:
                self.lookups.take()
                identity = await run_in_threadpool(self.accounts.identify_external, self.credentials, token)
        if not identity:
            self.invalid.take()
            raise HTTPException(
                401, "A valid bearer token is required", headers={"WWW-Authenticate": "Bearer"}
            )
        self.requests.take(peer, identity.username)
        if identity.username in self.policy.blocked_users:
            raise HTTPException(403, "Access denied")
        state = scope["state"]
        post = PostRequestContext.authenticated(
            state["pre_context"], user_id=identity.user_id, user_urn=identity.user_urn,
            user_type_id=identity.user_type_id, user_type_code=identity.role, tenant_urn=identity.user_urn,
        )
        state.update(identity=identity, post_context=post, request_context=post,
                     user_id=post.user_id, user_urn=post.user_urn, user_type_id=post.user_type_id,
                     user_type_code=post.user_type_code, tenant_urn=post.tenant_urn)
        request_fields.set({**request_fields.get(), "request_context": post})
        actor.set(identity)
        if self.security.limits_enabled:
            await run_in_threadpool(self.security.charge, "authenticated", 300)
        if identity.username:
            if self.security.blocks_enabled:
                await run_in_threadpool(self.security.check, user=identity.username)
            if self.security.limits_enabled:
                await run_in_threadpool(self.security.charge, "user:" + identity.username, 100)
        if role is Role.OPERATOR and identity.role != "operator":
            raise HTTPException(403, "Operator access required")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        with dependency_scope(scope):
            await self._request(scope, receive, send)

    async def _request(self, scope, receive, send):
        rid = request_id.get()
        started = monotonic()
        status = None

        async def private(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers.update(security_headers(scope))
                headers["X-Response-Time"] = f"{(monotonic() - started) * 1000:.1f}ms"
            await send(message)

        try:
            with self.step(__name__, "http.request"):
                await self.dispatch(scope, receive, private)
        except Exception as error:
            logger.error("request failed error=%s", type(error).__name__)
            status = status or 500
            raise
        finally:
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
            if scope["state"].get("audit_started"):
                try:
                    await run_in_threadpool(
                        self.security.audit,
                        rid,
                        "completed",
                        scope["method"],
                        route,
                        identity,
                        status,
                        started,
                    )
                except ApplicationError:
                    logger.error("audit completion failed urn=%s", rid)
            logger.info(
                "actor=%s role=%s method=%s route=%s status=%s elapsed_ms=%.1f",
                (identity.username or "service") if identity else "anonymous",
                identity.role if identity else "-",
                scope["method"],
                route,
                status,
                (monotonic() - started) * 1000,
            )

    async def dispatch(self, scope, receive, private):
        headers = Headers(scope=scope)
        try:
            with self.step(__name__, "request.transport"):
                validate_transport(scope, headers, MAX_BODY)
            if self.security.audit_enabled:
                await run_in_threadpool(self.security.audit, self.request_urn, "starting", scope["method"], "-")
                scope["state"]["audit_started"] = True
            with stage(logger, "authorize"):
                await self.authorize(scope, headers)
        except (HTTPException, ApplicationError) as error:
            response = failure(scope, error, {"Connection": "close"})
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

        source = bounded_receive
        if (
            self.credentials.private_key
            and scope["method"] == "POST"
            and scope["path"] in ("/auth/users", "/auth/login", "/refresh")
        ):
            try:
                raw = bytearray()
                while True:
                    part = await bounded_receive()
                    if part["type"] == "http.disconnect":
                        return
                    raw.extend(part.get("body", b""))
                    if not part.get("more_body"):
                        break
                plain = await run_in_threadpool(self.credentials.decrypt, raw, headers)
            except (HTTPException, ApplicationError) as error:
                return await failure(scope, error, {"Connection": "close"})(scope, receive, private)
            scope["headers"] = list(scope["headers"])
            modified = MutableHeaders(scope=scope)
            del modified["transfer-encoding"]
            modified["content-length"] = str(len(plain))
            modified["content-type"] = "application/json"
            sent = False

            async def source():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": plain, "more_body": False}

        with stage(logging.getLogger("server"), "api"):
            await self.app(scope, source, private)
