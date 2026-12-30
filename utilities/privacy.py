"""Last check on controller results. The login operation issues one bearer token.

Import sanitize, SECRET, TOKEN from utilities.privacy.

Class:
    None.

Method:
    sanitize(result, operation) (Any | dict): Sanitize privacy.

Var:
    SECRET (Any): Named value for secret.
    TOKEN (Any): Named value for token.
    PII (Any): Named value for pii.

Example:
    >>> from utilities.privacy import sanitize
    >>> from inspect import signature
    >>> 'result' in signature(sanitize).parameters
    True
"""
import re

from dtos.response.abstraction import IResponseDTO
from utilities.abstraction import IUtility

SECRET = re.compile(
    r"api_?key|secret|access_token|auth_token|private_key|password|bearer_token|refresh_token", re.I
)
TOKEN = re.compile(r"sk_(live|test)_\w{16,}|ghp_\w{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}", re.I)
PII = re.compile(r"\d{3}-\d{2}-\d{4}")


def _clean(item):
    """Clean privacy.

    Args:
        item (Any): Item.

    Returns:
        Any: Clean result.

    Raises:
        None.
    """
    if isinstance(item, IResponseDTO):
        item = item.model_dump()
    if isinstance(item, dict):
        return {key: _clean(value) for key, value in item.items() if not SECRET.search(key)}
    if isinstance(item, (list, tuple)):
        return [_clean(value) for value in item]
    if isinstance(item, str) and (
        PII.fullmatch(item)
        or re.fullmatch(r"\d{13,19}", item.replace("-", "").replace(" ", ""))
        or TOKEN.fullmatch(item)
        or "PRIVATE KEY-----" in item
    ):
        return "[REDACTED]"
    return item


@IUtility.step(__name__, "response.sanitize")
def sanitize(result, operation):
    """Sanitize privacy.

    Args:
        result (Any): Result.
        operation (Any): Operation.

    Returns:
        Any | dict: Sanitize result.

    Raises:
        None.
    """
    if operation == "login":
        if isinstance(result, IResponseDTO):
            result = result.model_dump()
        return {key: result[key] for key in ("access_token", "expires_in", "token_type")}
    return _clean(result)
