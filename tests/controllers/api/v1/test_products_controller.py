from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import ProductsController
from decorators.access import Role


class ProductsControllerTests(TestCase):
    def test_route_and_access(self):
        operation = Mock()
        controller = ProductsController(operation)
        self.assertEqual(controller.path, "/products")
        self.assertEqual(controller.methods, ("GET",))
        self.assertIs(controller.access_role, Role.READER)
        self.assertIs(controller.handle(), operation.execute.return_value)
        operation.execute.assert_called_once_with()
