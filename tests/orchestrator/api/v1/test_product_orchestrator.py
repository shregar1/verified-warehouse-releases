"""Test product orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_product_orchestrator.

Class:
    ProductOrchestratorTests: Exercise product orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.releases import ProductInput
from dtos.service.releases import ProductQuery
from orchestrator.api.v1.releases import ProductOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class ProductOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise product orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_count_and_sample_use_same_reader() (None): Verify that count and sample use same reader.

    Example:
        None.
    """

    def test_count_and_sample_use_same_reader(self):
        """Verify that count and sample use same reader.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        reader = service.product_reader.return_value
        reader.release.id = "published"
        reader.release.artifacts = {"daily": "v1"}
        reader.count.return_value = 4
        service.sample.return_value = [[1]]
        result = ProductOrchestrator(service).execute(ProductInput(name="daily"))
        service.product_reader.assert_called_once_with(ProductQuery(name="daily"))
        reader.count.assert_called_once_with("daily")
        service.sample.assert_called_once_with(reader, "daily")
        self.assertEqual(
            (result.rows, result.artifact, result.release, result.sample),
            (4, "v1", "published", [[1]]),
        )
