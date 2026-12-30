from dataclasses import dataclass


@dataclass(frozen=True)
class Identity:
    username: str | None
    role: str
    session: bytes | None = None
    external_expiry: int | None = None
