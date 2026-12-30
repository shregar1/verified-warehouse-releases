from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import HealthController
from decorators.access import Role
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class HealthControllerTests(IV1ControllerTest, TestCase):
    def test_route_and_access(self):
        operation = Mock()
        controller = HealthController(operation)
        self.assertEqual(controller.path, "/health")
        self.assertEqual(controller.methods, ("GET",))
        self.assertIs(controller.access_role, Role.PUBLIC)
        self.assertIs(controller.handle(), operation.execute.return_value)
        operation.execute.assert_called_once_with()
