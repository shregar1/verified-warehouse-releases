from pydantic import ConfigDict

from dtos.middleware.abstraction import IMiddlewareDTO


class AccessDTO(IMiddlewareDTO):
    """Explicit grants for an agent. Unknown actions always fail closed."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    read: bool
    write: bool
    delete: bool

    def can(self, action: str) -> bool:
        return {"read": self.read, "write": self.write, "delete": self.delete}.get(
            action, False
        )
