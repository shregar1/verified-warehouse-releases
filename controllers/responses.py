"""One response contract for controllers, early denials and framework errors."""

from http import HTTPStatus

from fastapi.responses import JSONResponse

from constants.request_headers import correlation_headers
from dependencies.dto import DTODependency
from dependencies.exception import ExceptionDependency
from exceptions.app import ApplicationError

MESSAGES = {
    "health": "Service is healthy",
    "release": "Release retrieved",
    "products": "Products retrieved",
    "product": "Product retrieved",
    "refresh": "Release published",
    "create": "User created",
    "remove": "User removed",
    "login": "Signed in",
    "logout": "Signed out",
    "me": "Identity retrieved",
}


def success(operation, data, urn, reference, response_dto=None):
    if response_dto is None:
        response_dto = DTODependency(operation)()
    return response_dto(
        transaction_urn=urn,
        reference_urn=reference,
        status="SUCCESS",
        response_message=MESSAGES[operation],
        response_key=operation.upper() + "_SUCCESS",
        data=data,
    )


def failure(scope, error, headers=None):
    if isinstance(error, ApplicationError):
        error = ExceptionDependency.resolve(error)
    state = scope["state"]
    urn = state["request_id"]
    reference = state["reference_urn"]
    status = error.status_code
    key = getattr(
        error,
        "key",
        {413: "REQUEST_TOO_LARGE", 422: "UNPROCESSABLE_ENTITY"}.get(status, HTTPStatus(status).name),
    )
    message = error.detail if isinstance(error.detail, str) else HTTPStatus(status).phrase
    error_dto = DTODependency(None)()
    body = error_dto(
        transaction_urn=urn,
        reference_urn=reference,
        status="FAILED",
        response_message=message,
        response_key=key,
        data={},
        errors=[],
    )
    return JSONResponse(
        body.model_dump(mode="json", by_alias=True),
        status,
        headers={
            **(error.headers or {}),
            **(headers or {}),
            "X-Request-ID": urn,
            **correlation_headers(urn, reference),
        },
    )
