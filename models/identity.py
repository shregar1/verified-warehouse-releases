from dataclasses import dataclass

from models.abstraction import IModel


@dataclass(frozen=True)
class Identity(IModel):
    username: str | None
    role: str
    session: bytes | None = None
    external_expiry: int | None = None
    user_id: int | None = None
    user_urn: str | None = None
    user_type_id: int | None = None
