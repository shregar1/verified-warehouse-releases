from unittest import TestCase

from controllers.api.v1 import CONTROLLERS
from decorators.access import Role, RoutePolicy
from tests.decorators.abstraction import IDecoratorTest


class RoutePolicyTests(IDecoratorTest, TestCase):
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

    def test_registry_matches_decorated_controllers_and_denies_agents(self):
        from constants.api.definition import APIS
        from dtos.middleware import APIDefinitionDTO, AccessDTO

        grants = AccessDTO(read=True, write=True, delete=True)
        self.assertEqual(len(APIS), 10)
        self.assertEqual(tuple(cls.definition for cls in CONTROLLERS), APIS)
        for controller in CONTROLLERS:
            definition, _ = controller.handle.__api__
            self.assertIs(controller.definition, definition)
            self.assertFalse(definition.agent_access.allows("agent", grants))
        with self.assertRaises(ValueError):
            APIDefinitionDTO(apis=(APIS[0], APIS[0]))
        with self.assertRaises(ValueError):
            APIDefinitionDTO(
                apis=(APIS[0], APIS[0].model_copy(update={"operation_id": "other"}))
            )
