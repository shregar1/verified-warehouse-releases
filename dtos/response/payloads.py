"""Public response data schemas. Storage identity and verifier fields stay private."""

from typing import Any, Literal

from pydantic import Field

from dtos.response.abstraction import IResponseDTO


class Health(IResponseDTO):
    status: Literal["ok"]


class Release(IResponseDTO):
    id: str
    artifacts: dict[str, str]


class Definition(IResponseDTO):
    owner: str
    dependencies: list[str]
    grain: list[str]


class Product(IResponseDTO):
    product: str
    release: str
    artifact: str
    rows: int
    sample: list[list[Any]]


class User(IResponseDTO):
    username: str | None
    role: Literal["operator", "reader"]


class Login(IResponseDTO):
    access_token: str = Field(repr=False)
    token_type: Literal["bearer"]
    expires_in: int


class Logout(IResponseDTO):
    status: Literal["signed out"]


class Removed(IResponseDTO):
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
