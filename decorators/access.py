"""Controller access metadata shared by the origin and the API schema."""

from enum import Enum

from starlette.routing import compile_path

from abstractions.abstraction import ILayer


class Role(Enum):
    PUBLIC = "public"
    READER = "reader"
    OPERATOR = "operator"


def access(role: Role):
    def declare(controller):
        controller.access_role = role
        return controller

    return declare


class RoutePolicy(ILayer):
    @ILayer.step(__name__, "policy.register")
    def __init__(self, controllers):
        self.rules = []
        self.roles = {}
        for controller in controllers:
            role = vars(controller).get("access_role")
            if not isinstance(role, Role):
                raise ValueError(f"Missing access policy for {controller.__name__}")
            pattern = compile_path(controller.path)[0]
            for method in controller.methods:
                key = method, controller.path
                if key in self.roles:
                    raise ValueError(f"Duplicate policy for {key}")
                self.roles[key] = role
                self.rules.append((method, pattern, role))

    @ILayer.step(__name__, "policy.required")
    def required(self, method, path):
        for verb, pattern, role in self.rules:
            if method == verb and pattern.fullmatch(path):
                return role
        # Documentation and unknown paths always require credentials.
        return Role.READER if method == "GET" else Role.OPERATOR
