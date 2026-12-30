"""Test api definition behavior.

Run these cases with python -m unittest tests.constants.api.definition.test_api_definition.

Class:
    APIDefinitionTests: Exercise API definition behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase

from constants.api.definition import APIDefinition, APIS
from constants.api.role import Role
from dtos.request.refresh import Refresh
from tests.constants.api.definition.abstraction import IDefinitionAPIConstantTest


class APIDefinitionTests(IDefinitionAPIConstantTest, TestCase):
    """Exercise API definition behavior.

    Attributes:
        None.

    Methods:
        test_each_operation_has_a_unique_route_and_explicit_access_policy() (None): Verify that each operation has a unique route and explicit access policy.

    Example:
        None.
    """

    def test_each_operation_has_a_unique_route_and_explicit_access_policy(self):
        """Verify that each operation has a unique route and explicit access policy.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.assertEqual(len(APIS), 10)
        self.assertEqual(len({(api.method, api.path) for api in APIS}), 10)
        for role, allowed in (
            (Role.PUBLIC, {"health", "login"}),
            (Role.READER, {"logout", "me", "release", "products", "product"}),
            (Role.OPERATOR, {"create", "remove", "refresh"}),
        ):
            self.assertEqual({api.operation_id for api in APIS if api.role == role}, allowed)
        self.assertIs(APIDefinition.REFRESH.request_model, Refresh)
        self.assertEqual(APIDefinition.REFRESH.method, "POST")
