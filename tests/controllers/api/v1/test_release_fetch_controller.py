"""Test release fetch controller behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_release_fetch_controller.

Class:
    ReleaseFetchControllerTests: Exercise release fetch controller behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import ReleaseFetchController
from decorators.access import Role
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class ReleaseFetchControllerTests(IV1ControllerTest, TestCase):
    """Exercise release fetch controller behavior.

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
        controller = ReleaseFetchController(operation)
        self.assertEqual(controller.path, "/release")
        self.assertEqual(controller.methods, ("GET",))
        self.assertIs(controller.access_role, Role.READER)
        self.assertIs(controller.handle(), operation.execute.return_value)
        operation.execute.assert_called_once_with()
