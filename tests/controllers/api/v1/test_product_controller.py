"""Test product controller behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_product_controller.

Class:
    ProductControllerTests: Exercise product controller behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import ProductController
from dtos.orchestrator.releases import ProductInput
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class ProductControllerTests(IV1ControllerTest, TestCase):
    """Exercise product controller behavior.

    Attributes:
        None.

    Methods:
        test_preserves_product_path() (None): Verify that preserves product path.

    Example:
        None.
    """

    def test_preserves_product_path(self):
        """Verify that preserves product path.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        flow = Mock()
        ProductController(flow).handle("daily_sales")
        flow.execute.assert_called_once_with(ProductInput(name="daily_sales"))
