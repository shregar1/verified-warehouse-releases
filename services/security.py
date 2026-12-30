"""Apply shared access policy through the configured security stores.

Import SecurityService from services.security. Resolve the service through its dependency provider before invoking business operations.

Class:
    SecurityService: Implement security business operations.

Method:
    None.

Var:
    None.

Example:
    >>> from services.security import SecurityService
    >>> from inspect import signature
    >>> 'subject' in signature(SecurityService.charge).parameters
    True
"""

from services.abstraction import IService


class SecurityService(IService):
    """Implement security business operations.

    Attributes:
        stores (Any): Stores.
        limits_enabled (bool): Limits enabled.
        blocks_enabled (bool): Blocks enabled.
        audit_enabled (bool): Audit enabled.

    Methods:
        charge(subject, limit) (None): Charge security service.
        check(**subjects) (None): Check security service.
        audit(urn, phase, method, route, identity=None, status=None, started=None) (None): Audit security service.

    Example:
        >>> from services.security import SecurityService
        >>> from inspect import signature
        >>> 'subject' in signature(SecurityService.charge).parameters
        True
    """

    def __init__(self, stores):
        """Initialize SecurityService with stores.

        Args:
            stores (Any): Stores.

        Returns:
            None.

        Raises:
            None.
        """
        self.stores = stores

    @property
    def limits_enabled(self):
        """Return limits enabled for SecurityService.

        Args:
            None.

        Returns:
            bool: Whether the limits enabled check succeeds.

        Raises:
            None.
        """
        return self.stores.redis is not None

    @property
    def blocks_enabled(self):
        """Return blocks enabled for SecurityService.

        Args:
            None.

        Returns:
            bool: Whether the blocks enabled check succeeds.

        Raises:
            None.
        """
        return self.stores.mongo is not None

    @property
    def audit_enabled(self):
        """Audit enabled.

        Args:
            None.

        Returns:
            bool: Whether the audit enabled check succeeds.

        Raises:
            None.
        """
        return bool(self.stores.audit_dsn)

    @IService.step(__name__, "security.charge")
    def charge(self, subject, limit):
        """Charge security service.

        Args:
            subject (Any): Subject.
            limit (int): Upper bound enforced by the operation.

        Returns:
            None.

        Raises:
            None.
        """
        self.stores.charge(subject, limit)

    @IService.step(__name__, "security.check")
    def check(self, **subjects):
        """Check security service.

        Args:
            subjects (dict): Subjects.

        Returns:
            None.

        Raises:
            None.
        """
        self.stores.check(**subjects)

    @IService.step(__name__, "security.audit")
    def audit(
        self, urn, phase, method, route, identity=None, status=None, started=None
    ):
        """Audit security service.

        Args:
            urn (str): Stable resource or transaction identifier.
            phase (Any): Phase.
            method (str): HTTP verb for the operation.
            route (Any): Route.
            identity (Any): Principal associated with this request.
            status (Any): Outcome or current state of the operation.
            started (Any): Started.

        Returns:
            None.

        Raises:
            None.
        """
        self.stores.audit(urn, phase, method, route, identity, status, started)
