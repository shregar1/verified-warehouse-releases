"""Define the common interface for tests.dtos.middleware.request_context.

Use this module when assembling fixtures and test helpers for request context middleware dtos.

Class:
    IRequestContextMiddlewareDTOTest: Define the shared request context middleware DTO test contract.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from tests.dtos.middleware.abstraction import IMiddlewareDTOTest


class IRequestContextMiddlewareDTOTest(IMiddlewareDTOTest):
    """Define the shared request context middleware DTO test contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        None.
    """
