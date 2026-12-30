from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.releases import ProductController
from dtos.orchestrator.releases import ProductInput


class ProductControllerTests(TestCase):
    def test_preserves_product_path(self):
        flow = Mock()
        ProductController(flow).handle("daily_sales")
        flow.execute.assert_called_once_with(ProductInput(name="daily_sales"))
