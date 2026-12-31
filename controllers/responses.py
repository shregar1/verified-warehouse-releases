"""One response contract for controllers, early denials and framework errors.

Import success, failure, MESSAGES from controllers.responses. Register the controller with the API router during application setup.

Class:
    None.

Method:
    success(operation, data, urn, reference, response_dto=None) (Any): Wrap the result in the standard success envelope.
    failure(scope, error, headers=None) (JSONResponse): Build the error envelope for a failed operation.
    prepare_failure(error) (Callable): Resolve a response type and public error details.

Var:
    MESSAGES (dict): Named value for messages.

Example:
    >>> from controllers.responses import success
    >>> from inspect import signature
    >>> 'operation' in signature(success).parameters
    True
"""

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
    """Wrap the result in the standard success envelope.

    Args:
        operation (Any): Operation.
        data (Any): Input data for this operation.
        urn (str): Stable resource or transaction identifier.
        reference (Any): Reference.
        response_dto (Any): Response dto.

    Returns:
        Any: Success result.

    Raises:
        None.
    """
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
    """Build the error envelope for a failed operation.

    Args:
        scope (Any): Context shared for this operation.
        error (Any): Failure to report or translate.
        headers (Mapping | None): Header values for the exchange.

    Returns:
        JSONResponse: Failure result.

    Raises:
        None.
    """
    return prepare_failure(error)(scope, headers)


def prepare_failure(error):
    """Resolve a response type and public error details.

    Args:
        error (Any): Domain or HTTP exception to translate.

    Returns:
        Callable: Build a fresh response with this error's public fields.

    Raises:
        None.
    """
    if isinstance(error, ApplicationError):
        error = ExceptionDependency.resolve(error)
    status = error.status_code
    key = getattr(
        error,
        "key",
        {413: "REQUEST_TOO_LARGE", 422: "UNPROCESSABLE_ENTITY"}.get(status, HTTPStatus(status).name),
    )
    message = error.detail if isinstance(error.detail, str) else HTTPStatus(status).phrase
    error_dto = DTODependency(None)()
    defaults = dict(error.headers or {})

    def respond(scope, headers=None):
        """Render an error without sharing any request state.

        Args:
            scope (dict): The current ASGI request.
            headers (dict | None): Additional response headers.

        Returns:
            JSONResponse: A new envelope with this attempt's timestamp and URNs.

        Raises:
            None.
        """
        state = scope["state"]
        urn = state["request_id"]
        reference = state["reference_urn"]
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
                **defaults,
                **(headers or {}),
                "X-Request-ID": urn,
                **correlation_headers(urn, reference),
            },
        )

    return respond
