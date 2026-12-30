from unittest import TestCase
from unittest.mock import Mock

from models.product import Product
from orchestrator.api.v1.releases import ProductsOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class ProductsOrchestratorTests(IV1OrchestratorTest, TestCase):
    def test_hides_queries_and_contract(self):
        service = Mock()
        service.products.return_value = {
            "monthly": Product("Reports", ("daily",), ("month",), "private", "internal")
        }
        item = ProductsOrchestrator(service).execute()["monthly"]
        self.assertEqual(
            item.model_dump(),
            {"owner": "Reports", "dependencies": ["daily"], "grain": ["month"]},
        )
