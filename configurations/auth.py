"""Provide auth configurations operations.

Import service_tokens from configurations.auth.

Class:
    None.

Method:
    service_tokens(token, operator_token) (tuple): Require a reader credential and prevent the operator from sharing it.

Var:
    None.

Example:
    >>> from configurations.auth import service_tokens
    >>> from inspect import signature
    >>> 'token' in signature(service_tokens).parameters
    True
"""

import os
import secrets


def service_tokens(token, operator_token):
    """Require a reader credential and prevent the operator from sharing it.

    Args:
        token (Any): Token associated with the operation.
        operator_token (str): Credential for privileged warehouse operations.

    Returns:
        tuple: Service tokens result.

    Raises:
        ValueError: WAREHOUSE_TOKEN is required even on loopback. WAREHOUSE_OPERATOR_TOKEN must differ from WAREHOUSE_TOKEN.
    """
    reader = os.fsencode((token or "").strip())
    operator = os.fsencode((operator_token or "").strip())
    if not reader:
        raise ValueError("WAREHOUSE_TOKEN is required even on loopback")
    if secrets.compare_digest(reader, operator):
        raise ValueError("WAREHOUSE_OPERATOR_TOKEN must differ from WAREHOUSE_TOKEN")
    return reader, operator
