from unittest import TestCase

from controllers.api.v1 import CONTROLLERS
from decorators.access import Role, RoutePolicy


class RoutePolicyTests(TestCase):
    def test_access_by_verb_and_path(self):
        policy = RoutePolicy(CONTROLLERS)
        self.assertIs(policy.required("GET", "/health"), Role.PUBLIC)
        self.assertIs(policy.required("GET", "/products/item"), Role.READER)
        self.assertIs(policy.required("POST", "/refresh"), Role.OPERATOR)
        self.assertIs(policy.required("DELETE", "/auth/users/alice"), Role.OPERATOR)
        self.assertIs(policy.required("POST", "/health"), Role.OPERATOR)

    def test_duplicate_routes_fail_at_startup(self):
        with self.assertRaises(ValueError):
            RoutePolicy([CONTROLLERS[0]] * 2)
