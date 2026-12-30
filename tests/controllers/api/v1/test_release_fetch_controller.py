from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import ReleaseFetchController
from decorators.access import Role


class ReleaseFetchControllerTests(TestCase):
    def test_route_and_access(self):
        operation = Mock()
        controller = ReleaseFetchController(operation)
        self.assertEqual(controller.path, "/release")
        self.assertEqual(controller.methods, ("GET",))
        self.assertIs(controller.access_role, Role.READER)
        self.assertIs(controller.handle(), operation.execute.return_value)
        operation.execute.assert_called_once_with()
