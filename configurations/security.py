"""Local policy loaded once per service start. Invalid configuration stops startup.

Import SecurityPolicy from configurations.security.

Class:
    SecurityPolicy: Define the rules for security.

Method:
    None.

Var:
    None.

Example:
    >>> from configurations.security import SecurityPolicy
    >>> callable(SecurityPolicy.from_env)
    True
"""
import os
import re
from dataclasses import dataclass
from ipaddress import ip_address, ip_network

from configurations.abstraction import IConfiguration


@dataclass(frozen=True)
class SecurityPolicy(IConfiguration):
    """Define the rules for security.

    Attributes:
        allowed (tuple): Allowed.
        denied (tuple): Denied.
        blocked_users (frozenset[str]): Blocked users.
        production (bool): Production.

    Methods:
        from_env() (Any): Load SecurityPolicy settings from the environment.
        permits(peer) (bool): Check whether the peer address satisfies the configured access rules.

    Example:
        >>> from configurations.security import SecurityPolicy
        >>> callable(SecurityPolicy.from_env)
        True
    """
    allowed: tuple = ()
    denied: tuple = ()
    blocked_users: frozenset[str] = frozenset()
    production: bool = False

    @classmethod
    @IConfiguration.step(__name__, "configuration.security")
    def from_env(cls):
        """Load SecurityPolicy settings from the environment.

        Args:
            None.

        Returns:
            Any: From env result for SecurityPolicy.

        Raises:
            ValueError: Invalid WAREHOUSE_BLOCKED_USERS. WAREHOUSE_ENV must be local or production.
        """
        def entries(name):
            """Return entries.

            Args:
                name (Any): Name that identifies the requested item.

            Returns:
                Any | tuple: Entries result.

            Raises:
                ValueError: Empty entry in WAREHOUSE_name.
            """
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
        """Check whether the peer address satisfies the configured access rules.

        Args:
            peer (Any): Peer.

        Returns:
            bool: Whether the permits check succeeds.

        Raises:
            None.
        """
        if not self.allowed and not self.denied:
            return True
        try:
            address = ip_address(peer)
        except ValueError:
            return False
        return not any(address in network for network in self.denied) and (
            not self.allowed or any(address in network for network in self.allowed)
        )
