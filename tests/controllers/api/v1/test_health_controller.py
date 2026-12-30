"""Test health controller behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_health_controller.

Class:
    HealthControllerTests: Exercise health controller behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import HealthController
from decorators.access import Role
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class HealthControllerTests(IV1ControllerTest, TestCase):
    """Exercise health controller behavior.

    Attributes:
        None.

    Methods:
        test_route_and_access() (None): Verify that route and access.

    Example:
        None.
    """

    def test_route_and_access(self):
        """Verify that route and access.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        operation = Mock()
        controller = HealthController(operation)
        self.assertEqual(controller.path, "/health")
        self.assertEqual(controller.methods, ("GET",))
        self.assertIs(controller.access_role, Role.PUBLIC)
        self.assertIs(controller.handle(), operation.execute.return_value)
        operation.execute.assert_called_once_with()
