from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    username: str | None
    role: str
    session: bytes | None = None
    external_expiry: int | None = None
    user_id: int | None = None
    user_urn: str | None = None
    user_type_id: int | None = None
