"""Bind validated correlation values before authentication or body parsing.

Import RequestContextMiddleware, bind_context from middlewares.request.context. Install the middleware through the application middleware factory.

Class:
    RequestContextMiddleware: Establish request correlation and isolate context until the response completes.

Method:
    bind_context(state) (Iterator): Bind context.

Var:
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from middlewares.request.context import RequestContextMiddleware
    >>> from inspect import signature
    >>> 'app' in signature(RequestContextMiddleware).parameters
    True
"""

import logging
from contextlib import contextmanager
from uuid import uuid4

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders

from abstractions.abstraction import (
    actor,
    reference_urn,
    request_fields,
    request_id,
)
from abstractions.dependency import dependency_scope
from constants.request_headers import correlation_headers, verified_headers
from controllers.responses import failure, prepare_failure
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from dtos.middleware.request_context import PreRequestContext
from exceptions.app import ServerBusy
from middlewares.request.abstraction import IRequestMiddleware
from middlewares.security import retry_headers, security_headers
from utilities.hmac import DeviceHMAC

logger = logging.getLogger(__name__)


@contextmanager
def bind_context(state):
    """Bind context.

    Args:
        state (Any): Resources attached to the application instance.

    Returns:
        Iterator: Values yielded during bind context.

    Raises:
        None.
    """
    fields = {key: state[key] for key in ("reference_id", "idempotency_key", "device_fingerprint")}
    fields["request_context"] = state.get("request_context")
    transaction_token = request_id.set(state["urn"])
    reference_token = reference_urn.set(state["reference_id"])
    fields_token = request_fields.set(fields)
    actor_token = actor.set(state.get("identity"))
    try:
        yield
    finally:
        actor.reset(actor_token)
        request_fields.reset(fields_token)
        reference_urn.reset(reference_token)
        request_id.reset(transaction_token)


class RequestContextMiddleware(IRequestMiddleware):
    """Establish request correlation and isolate context until the response completes.

    Attributes:
        pre_request_context_dto (DTODependency): Injected DTO dependency.
        app (Any): Application that owns the request lifecycle.
        signer (DeviceHMAC): Signer.
        request_slots (RequestBudget): Shared budget for active HTTP requests.
        busy (Callable): Render a correlated overload response.

    Methods:
        None.

    Example:
        >>> from middlewares.request.context import RequestContextMiddleware
        >>> from inspect import signature
        >>> 'app' in signature(RequestContextMiddleware).parameters
        True
    """
    pre_request_context_dto = DTODependency(PreRequestContext)

    def __init__(self, app, *, signer: DeviceHMAC, request_slots):
        """Initialize RequestContextMiddleware with app, signer.

        Args:
            app (Any): Application that owns the request lifecycle.
            signer (DeviceHMAC): Signer.
            request_slots (RequestBudget): Shared budget for active HTTP requests.

        Returns:
            None.

        Raises:
            None.
        """
        self.app = app
        self.signer = signer
        self.request_slots = request_slots
        self.busy = prepare_failure(ExceptionDependency.create(ServerBusy, retry_after=1))

    async def __call__(self, scope, receive, send):
        """Apply request context to the ASGI exchange.

        Args:
            scope (Any): Context shared for this operation.
            receive (Callable): Callback that reads the next ASGI event.
            send (Callable): Callback that forwards an outgoing ASGI event.

        Returns:
            Any: Value produced by invoking RequestContextMiddleware.

        Raises:
            None.
        """
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        urn = uuid4().hex
        fields, error = verified_headers(Headers(scope=scope), self.signer)
        ref = fields["reference_id"]
        state = scope.setdefault("state", {})
        state.update(
            request_id=urn, urn=urn, transaction_id=urn, transaction_urn=urn, reference_urn=ref, **fields
        )

        async def respond(message):
            """Respond context.

            Args:
                message (Any): Message associated with the operation.

            Returns:
                None.

            Raises:
                None.
            """
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = urn
                headers.update(correlation_headers(urn, ref))
            await send(message)

        with bind_context(state), dependency_scope(scope):
            if error:
                logger.warning("Rejected request: %s", error)
                error = ExceptionDependency.create(HTTPException, 400, error)
                headers = {**security_headers(scope), "Connection": "close"}
                return await failure(scope, error, headers)(scope, receive, respond)
            # Authenticate the device and retain correlation even under saturation.
            # Reject before creating the remaining dependencies or reading a body.
            if not self.request_slots.acquire():
                headers = {**security_headers(scope), **retry_headers(scope)}
                busy = self.busy
                if DTODependency(None) in scope["app"].dependency_overrides:
                    busy = prepare_failure(ExceptionDependency.create(ServerBusy, retry_after=1))
                return await busy(scope, headers)(scope, receive, send)
            try:
                pre = self.pre_request_context_dto.from_verified(
                    urn, ref, fields["device_fingerprint"], fields["idempotency_key"]
                )
                state.update(pre_context=pre, request_context=pre)
                request_fields.set({**request_fields.get(), "request_context": pre})
                async def timeout():
                    """Send the usual correlated failure envelope before headers are committed.

                    Args:
                        None.

                    Returns:
                        None.

                    Raises:
                        None.
                    """
                    error = ExceptionDependency.create(HTTPException, 504, "Read deadline exceeded")
                    headers = {**security_headers(scope), "Connection": "close"}
                    await failure(scope, error, headers)(scope, receive, respond)

                await self.request_slots.dispatch(self.app, scope, receive, respond, timeout)
            finally:
                self.request_slots.release()
