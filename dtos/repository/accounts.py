"""Storage contracts contain verifier material, never the password or bearer token."""
from typing import Literal, NamedTuple

from pydantic import Field

from dtos.repository.abstraction import IRepositoryDTO


class InsertUser(IRepositoryDTO):
    username: str
    role: Literal["reader", "operator"]
    salt: bytes = Field(repr=False, exclude=True)
    verifier: bytes = Field(repr=False, exclude=True)


class PasswordRecord(IRepositoryDTO):
    user_id: int
    salt: bytes = Field(repr=False, exclude=True)
    verifier: bytes = Field(repr=False, exclude=True)


class InsertSession(IRepositoryDTO):
    digest: bytes = Field(repr=False, exclude=True)
    user_id: int
    issued_at: int
    expires_at: int


class SessionIdentity(NamedTuple):
    username: str
    role: str
    user_id: int
    user_urn: str
    user_type_id: int
