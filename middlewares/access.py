"""Single-process origin controls. Never trust client-supplied forwarding headers.

Import Access, MAX_BODY, NO_STORE from middlewares.access. Install the middleware through the application middleware factory.

Class:
    Access: Define access behavior for IMiddleware.

Method:
    None.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    logger (Logger): Logger for events emitted by this module.
    MAX_BODY (int): Named value for max body.
    NO_STORE (dict): Named value for no store.

Example:
    >>> from middlewares.access import Access
    >>> from inspect import signature
    >>> 'scope' in signature(Access.authorize).parameters
    True
"""

import asyncio
import logging
import secrets
from time import monotonic

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders

from abstractions.abstraction import actor, request_fields, request_id
from controllers.responses import failure
from decorators.access import Role
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dependencies.utility import UtilityDependency
from dtos.middleware.request_context import PostRequestContext
from exceptions.app import ApplicationError, RateLimited
from middlewares.abstraction import IMiddleware
from middlewares.security import retry_headers, security_headers, validate_transport

stage = UtilityDependency("stage").get()


logger = logging.getLogger("access")

MAX_BODY = 8192
NO_STORE = {"Cache-Control": "no-store"}


class Access(IMiddleware):
    """Define access behavior for IMiddleware.

    Attributes:
        post_request_context_dto (DTODependency): Injected DTO dependency.
        credentials (Any): Authentication material for the account.
        security (Any): Security.
        routes (Any): Operations registered with the application.
        policy (Any): Policy.
        app (Any): Application that owns the request lifecycle.
        accounts (Any): Accounts.
        public (Any): Public.
        login (Any): Login.
        requests (Any): Requests.
        lookups (Any): Lookups.
        invalid (Any): Invalid.
        reader_budget (Budget | None): Separate local service-reader budget if configured.

    Methods:
        authorize(scope, headers) (Any): Check the caller’s credentials and required role before dispatch.
        dispatch(scope, receive, private) (Any | None): Dispatch access.

    Example:
        >>> from middlewares.access import Access
        >>> from inspect import signature
        >>> 'scope' in signature(Access.authorize).parameters
        True
    """
    post_request_context_dto = DTODependency(PostRequestContext)

    def __init__(
        self, app, accounts, tokens, clock, routes, policy, credentials, security, read_limit
    ):
        """Initialize Access.

        Args:
            app (Any): Application that owns the request lifecycle.
            accounts (Any): Accounts.
            tokens (Any): Tokens.
            clock (Callable): Time source used to evaluate expiry or elapsed time.
            routes (Any): Operations registered with the application.
            policy (Any): Policy.
            credentials (Any): Authentication material for the account.
            security (Any): Security.
            read_limit (int | None): Optional separate local benchmark reader budget.

        Returns:
            None.

        Raises:
            None.
        """
        self.credentials = credentials
        self.security = security
        self.routes = routes
        self.policy = policy
        self.app = app
        self.accounts = accounts
        self.reader, self.operator = tokens
        budget = UtilityDependency("budget").get()
        self.public = budget(120, clock)
        self.login = budget(10, clock)
        self.requests = UtilityDependency("principal_budget")(clock)
        self.reader_budget = budget(read_limit, clock) if read_limit is not None else None
        self.lookups = budget(360, clock)
        self.invalid = budget(60, clock)

    async def authorize(self, scope, headers):
        """Check the caller’s credentials and required role before dispatch.

        Args:
            scope (Any): Context shared for this operation.
            headers (Mapping): Header values for the exchange.

        Returns:
            Any: Authorize result for Access.

        Raises:
            HTTPException: When not self.policy.permits(peer) evaluates to true. The operation reports HTTP exception. When not identity evaluates to true. When identity.username in self.policy.blocked_users evaluates to true. When role is Role.OPERATOR and identity.role != 'operator' evaluates to true.
        """
        peer = (scope.get("client") or ("",))[0]
        if not self.policy.permits(peer):
            raise ExceptionDependency.create(HTTPException, 403, "Access denied")
        # Alpha has no authenticated agent gateway. Never downgrade an agent to a bearer client.
        if any(key in headers for key in ("x-agent", "x-agent-key", "x-mcp-key")):
            raise ExceptionDependency.create(HTTPException, 403, "Agent access is disabled")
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
                identity = await run_in_threadpool(
                    self.accounts.identify_external, self.credentials, token
                )
        if not identity:
            self.invalid.take()
            raise ExceptionDependency.create(
                HTTPException,
                401,
                "A valid bearer token is required",
                headers={"WWW-Authenticate": "Bearer"},
            )
        # Only the disposable benchmark app supplies this independent rolling window.
        # Public requests, named users, operators and all writes keep their usual quotas.
        if (
            self.reader_budget is not None and scope["method"] == "GET"
            and identity.username is None and identity.role == "reader"
        ):
            self.reader_budget.take()
        else:
            self.requests.take(peer, identity.username)
        if identity.username in self.policy.blocked_users:
            raise ExceptionDependency.create(HTTPException, 403, "Access denied")
        state = scope["state"]
        post = self.post_request_context_dto.authenticated(
            state["pre_context"],
            user_id=identity.user_id,
            user_urn=identity.user_urn,
            user_type_id=identity.user_type_id,
            user_type_code=identity.role,
            tenant_urn=identity.user_urn,
        )
        state.update(
            identity=identity,
            post_context=post,
            request_context=post,
            user_id=post.user_id,
            user_urn=post.user_urn,
            user_type_id=post.user_type_id,
            user_type_code=post.user_type_code,
            tenant_urn=post.tenant_urn,
        )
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
            raise ExceptionDependency.create(HTTPException, 403, "Operator access required")

    async def __call__(self, scope, receive, send):
        """Invoke Access with the supplied arguments.

        Args:
            scope (Any): Context shared for this operation.
            receive (Callable): Callback that reads the next ASGI event.
            send (Callable): Callback that forwards an outgoing ASGI event.

        Returns:
            Any: Value produced by invoking Access.

        Raises:
            None.
        """
        if scope["type"] == "websocket":
            return await send({"type": "websocket.close", "code": 1008})
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        await self._request(scope, receive, send)

    async def _request(self, scope, receive, send):
        """Request access.

        Args:
            scope (Any): Context shared for this operation.
            receive (Callable): Callback that reads the next ASGI event.
            send (Callable): Callback that forwards an outgoing ASGI event.

        Returns:
            None.

        Raises:
            None.
        """
        rid = request_id.get()
        started = monotonic()
        status = None

        async def private(message):
            """Process private.

            Args:
                message (Any): Message associated with the operation.

            Returns:
                None.

            Raises:
                None.
            """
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
        """Dispatch access.

        Args:
            scope (Any): Context shared for this operation.
            receive (Callable): Callback that reads the next ASGI event.
            private (Any): Private.

        Returns:
            Any | None: Dispatch result for Access.

        Raises:
            None.
        """
        headers = Headers(scope=scope)
        try:
            with self.step(__name__, "request.transport"):
                validate_transport(scope, headers, MAX_BODY)
            if self.security.audit_enabled:
                await run_in_threadpool(
                    self.security.audit, self.request_urn, "starting", scope["method"], "-"
                )
                scope["state"]["audit_started"] = True
            with stage(logger, "authorize"):
                await self.authorize(scope, headers)
        except (HTTPException, ApplicationError) as error:
            extra = retry_headers(scope) if isinstance(error, RateLimited) else {"Connection": "close"}
            response = failure(scope, error, extra)
            return await response(scope, receive, private)

        # Count actual bytes too, including requests sent without Content-Length.
        remaining = MAX_BODY
        deadline = asyncio.get_running_loop().time() + 10

        async def bounded_receive():
            """Return bounded receive.

            Args:
                None.

            Returns:
                Any: Message returned to the caller.

            Raises:
                HTTPException: When the underlying operation raises TimeoutError. When remaining < 0 evaluates to true.
            """
            nonlocal remaining
            try:
                async with asyncio.timeout_at(deadline):
                    message = await receive()
            except TimeoutError:
                raise ExceptionDependency.create(
                    HTTPException, 408, "Request timed out", headers={"Connection": "close"}
                ) from None
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise ExceptionDependency.create(
                    HTTPException, 413, "Request too large", headers={"Connection": "close"}
                )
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
                """Return source.

                Args:
                    None.

                Returns:
                    Any | dict: Source result.

                Raises:
                    None.
                """
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": plain, "more_body": False}

        with stage(logging.getLogger("server"), "api"):
            await self.app(scope, source, private)
