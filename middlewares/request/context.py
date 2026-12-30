"""Bind validated correlation values before authentication or body parsing."""

import logging
from contextlib import contextmanager
from uuid import uuid4

from fastapi import HTTPException
from starlette.datastructures import Headers, MutableHeaders

from abstractions.abstraction import (
    ILayer,
    actor,
    reference_urn,
    request_fields,
    request_id,
)
from constants.request_headers import correlation_headers, parse_headers
from controllers.responses import failure
from middlewares.security import security_headers

logger = logging.getLogger(__name__)


@contextmanager
def bind_context(state):
    fields = {key: state[key] for key in ("reference_id", "idempotency_key", "device_fingerprint")}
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


class RequestContextMiddleware(ILayer):
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        urn = uuid4().hex
        fields, error = parse_headers(Headers(scope=scope))
        ref = fields["reference_id"]
        state = scope.setdefault("state", {})
        state.update(
            request_id=urn, urn=urn, transaction_id=urn, transaction_urn=urn, reference_urn=ref, **fields
        )

        async def respond(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = urn
                headers.update(correlation_headers(urn, ref))
            await send(message)

        with bind_context(state):
            if error:
                logger.warning("Rejected request: %s", error)
                error = HTTPException(400, error)
                headers = {**security_headers(scope), "Connection": "close"}
                return await failure(scope, error, headers)(scope, receive, respond)
            await self.app(scope, receive, respond)
