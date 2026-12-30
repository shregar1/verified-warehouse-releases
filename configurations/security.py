"""Local policy loaded once per service start. Invalid configuration stops startup."""
import os
import re
from dataclasses import dataclass
from ipaddress import ip_address, ip_network

from configurations.abstraction import IConfiguration


@dataclass(frozen=True)
class SecurityPolicy(IConfiguration):
    allowed: tuple = ()
    denied: tuple = ()
    blocked_users: frozenset[str] = frozenset()
    production: bool = False

    @classmethod
    @IConfiguration.step(__name__, "configuration.security")
    def from_env(cls):
        def entries(name):
            raw = os.environ.get("WAREHOUSE_" + name)
            if raw is None:
                return ()
            values = tuple(v.strip() for v in raw.split(","))
            if not all(values):
                raise ValueError(f"Empty entry in WAREHOUSE_{name}")
            return values

        users = frozenset(entries("BLOCKED_USERS"))
        if any(not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,63}", user) for user in users):
            raise ValueError("Invalid WAREHOUSE_BLOCKED_USERS")
        mode = os.getenv("WAREHOUSE_ENV", "local")
        if mode not in {"local", "production"}:
            raise ValueError("WAREHOUSE_ENV must be local or production")
        return cls(
            tuple(map(ip_network, entries("ALLOWED_CIDRS"))),
            tuple(map(ip_network, entries("DENIED_CIDRS"))),
            users,
            mode == "production",
        )

    def permits(self, peer):
        if not self.allowed and not self.denied:
            return True
        try:
            address = ip_address(peer)
        except ValueError:
            return False
        return not any(address in network for network in self.denied) and (
            not self.allowed or any(address in network for network in self.allowed)
        )
