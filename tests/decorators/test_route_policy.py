"""Test route policy behavior.

Run these cases with python -m unittest tests.decorators.test_route_policy.

Class:
    RoutePolicyTests: Exercise route policy behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from controllers.api.v1 import CONTROLLERS
from decorators.access import Role, RoutePolicy
from tests.decorators.abstraction import IDecoratorTest


class RoutePolicyTests(IDecoratorTest, TestCase):
    """Exercise route policy behavior.

    Attributes:
        None.

    Methods:
        test_access_by_verb_and_path() (None): Verify that access by verb and path.
        test_duplicate_routes_fail_at_startup() (None): Verify that duplicate routes fail at startup.
        test_registry_matches_decorated_controllers_and_denies_agents() (None): Verify that registry matches decorated controllers and denies agents.

    Example:
        None.
    """

    def test_access_by_verb_and_path(self):
        """Verify that access by verb and path.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        policy = RoutePolicy(CONTROLLERS)
        self.assertIs(policy.required("GET", "/health"), Role.PUBLIC)
        self.assertIs(policy.required("GET", "/products/item"), Role.READER)
        self.assertIs(policy.required("POST", "/refresh"), Role.OPERATOR)
        self.assertIs(policy.required("DELETE", "/auth/users/alice"), Role.OPERATOR)
        self.assertIs(policy.required("POST", "/health"), Role.OPERATOR)

    def test_duplicate_routes_fail_at_startup(self):
        """Verify that duplicate routes fail at startup.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(ValueError):
            RoutePolicy([CONTROLLERS[0]] * 2)

    def test_registry_matches_decorated_controllers_and_denies_agents(self):
        """Verify that registry matches decorated controllers and denies agents.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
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
