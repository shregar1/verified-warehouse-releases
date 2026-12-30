"""Public response data schemas. Storage identity and verifier fields stay private.

Import Health, Release, Definition from dtos.response.payloads.

Class:
    Health: Describe the application health response.
    Release: Expose the release identifier and its product versions to the client.
    Definition: Describe the fields carried by Definition.
    Product: Describe the fields carried by Product.
    User: Describe the fields carried by User.
    Login: Describe the fields carried by Login.
    Logout: Describe the fields carried by Logout.
    Removed: Describe the fields carried by Removed.

Method:
    None.

Var:
    PAYLOADS (dict): Named value for payloads.

Example:
    >>> from dtos.response.payloads import Health
    >>> 'status' in Health.model_fields
    True
"""

from typing import Any, Literal

from pydantic import Field

from dtos.response.abstraction import IResponseDTO


class Health(IResponseDTO):
    """Describe the application health response.

    Attributes:
        status (Literal['ok']): Outcome or current state of the operation.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Health
        >>> 'status' in Health.model_fields
        True
    """
    status: Literal["ok"]


class Release(IResponseDTO):
    """Expose the release identifier and its product versions to the client.

    Attributes:
        id (str): Id.
        artifacts (dict[str, str]): Product names mapped to their physical versions.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Release
        >>> release = Release(id="r1", artifacts={})
        >>> release.id
        'r1'
    """
    id: str
    artifacts: dict[str, str]


class Definition(IResponseDTO):
    """Describe the fields carried by Definition.

    Attributes:
        owner (str): Principal or squad responsible for this resource.
        dependencies (list[str]): Inputs required before this operation can run.
        grain (list[str]): Columns that uniquely identify an output row.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Definition
        >>> 'owner' in Definition.model_fields
        True
    """
    owner: str
    dependencies: list[str]
    grain: list[str]


class Product(IResponseDTO):
    """Describe the fields carried by Product.

    Attributes:
        product (str): Product to build, verify or read.
        release (str): Published snapshot used for this operation.
        artifact (str): Physical table holding a product version.
        rows (int): Rows returned or counted by the query.
        sample (list[list[Any]]): Bounded selection of rows for inspection.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Product
        >>> 'product' in Product.model_fields
        True
    """
    product: str
    release: str
    artifact: str
    rows: int
    sample: list[list[Any]]


class User(IResponseDTO):
    """Describe the fields carried by User.

    Attributes:
        username (str | None): Account name used for lookup.
        role (Literal['operator', 'reader']): Access level assigned to the principal.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import User
        >>> 'username' in User.model_fields
        True
    """
    username: str | None
    role: Literal["operator", "reader"]


class Login(IResponseDTO):
    """Describe the fields carried by Login.

    Attributes:
        access_token (str): Bearer credential issued to the authenticated user.
        token_type (Literal['bearer']): Token type.
        expires_in (int): Lifetime of the credential in seconds.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Login
        >>> 'access_token' in Login.model_fields
        True
    """
    access_token: str = Field(repr=False)
    token_type: Literal["bearer"]
    expires_in: int


class Logout(IResponseDTO):
    """Describe the fields carried by Logout.

    Attributes:
        status (Literal['signed out']): Outcome or current state of the operation.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Logout
        >>> 'status' in Logout.model_fields
        True
    """
    status: Literal["signed out"]


class Removed(IResponseDTO):
    """Describe the fields carried by Removed.

    Attributes:
        removed (str): Removed.

    Methods:
        None.

    Example:
        >>> from dtos.response.payloads import Removed
        >>> 'removed' in Removed.model_fields
        True
    """
    removed: str


PAYLOADS = {
    "health": Health,
    "release": Release,
    "refresh": Release,
    "products": dict[str, Definition],
    "product": Product,
    "me": User,
    "create": User,
    "login": Login,
    "logout": Logout,
    "remove": Removed,
}
