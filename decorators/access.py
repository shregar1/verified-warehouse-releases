from starlette.routing import compile_path

from constants.api.role import Role
from decorators.abstraction import IDecorator

__all__ = ["Role", "RoutePolicy"]


class RoutePolicy(IDecorator):
    @IDecorator.step(__name__, "policy.register")
    def __init__(self, controllers):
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
        for verb, pattern, role in self.rules:
            if method == verb and pattern.fullmatch(path):
                return role
        # Documentation and unknown paths always require credentials.
        return Role.READER if method == "GET" else Role.OPERATOR
