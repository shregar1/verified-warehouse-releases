"""Define the rules for route.

Import RoutePolicy from decorators.access.

Class:
    RoutePolicy: Define the rules for route.

Method:
    None.

Var:
    None.

Example:
    >>> from decorators.access import Role
    >>> Role is not None
    True
"""

from starlette.routing import compile_path

from constants.api.role import Role
from decorators.abstraction import IDecorator

__all__ = ["Role", "RoutePolicy"]


class RoutePolicy(IDecorator):
    """Define the rules for route.

    Attributes:
        rules (list): Rules.
        roles (dict): Roles.

    Methods:
        required(method, path) (Any): Find the access level required by the matched operation.

    Example:
        >>> from decorators.access import RoutePolicy
        >>> from inspect import signature
        >>> 'method' in signature(RoutePolicy.required).parameters
        True
    """

    @IDecorator.step(__name__, "policy.register")
    def __init__(self, controllers):
        """Initialize RoutePolicy with controllers.

        Args:
            controllers (Any): Controllers.

        Returns:
            None.

        Raises:
            ValueError: Missing access policy for controller. name. Duplicate policy for key.
        """
        self.rules = []
        self.roles = {}
        for controller in controllers:
            role = getattr(getattr(controller, "definition", None), "role", None)
            if not isinstance(role, Role):
                raise ValueError(f"Missing access policy for {controller.__name__}")
            pattern = compile_path(controller.path)[0]
            for method in controller.methods:
                key = method, controller.path
                if key in self.roles:
                    raise ValueError(f"Duplicate policy for {key}")
                self.roles[key] = role
                self.rules.append((method, pattern, role))

    @IDecorator.step(__name__, "policy.required")
    def required(self, method, path):
        """Find the access level required by the matched operation.

        Args:
            method (str): HTTP verb for the operation.
            path (str | Path): Location of the target resource.

        Returns:
            Any: Required result for RoutePolicy.

        Raises:
            None.
        """
        for verb, pattern, role in self.rules:
            if method == verb and pattern.fullmatch(path):
                return role
        # Documentation and unknown paths always require credentials.
        return Role.READER if method == "GET" else Role.OPERATOR
