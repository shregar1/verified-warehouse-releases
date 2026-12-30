"""Test refresh orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_refresh_orchestrator.

Class:
    RefreshOrchestratorTests: Exercise refresh orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from contextlib import nullcontext
from types import MappingProxyType
from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.releases import RefreshInput
from dtos.service.releases import RefreshClaim, RefreshCommand
from models.release import Release
from orchestrator.api.v1.releases import RefreshOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class RefreshOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise refresh orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_replay_skips_all_mutations() (None): Verify that replay skips all mutations.
        test_fresh_refresh_preserves_requested_subset() (None): Verify that fresh refresh preserves requested subset.

    Example:
        None.
    """

    def test_replay_skips_all_mutations(self):
        """Verify that replay skips all mutations.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        previous = Release("r1", MappingProxyType({"monthly": "v1"}))
        service.claim.return_value = nullcontext(RefreshClaim(previous=previous))
        result = RefreshOrchestrator(service).execute(
            RefreshInput(products=("monthly",))
        )
        service.claim.assert_called_once_with(RefreshCommand(products=("monthly",)))
        self.assertTrue(result.replayed)
        self.assertEqual(result.release.id, "r1")
        service.admit.assert_not_called()
        service.prune.assert_not_called()
        service.build.assert_not_called()
        service.publish.assert_not_called()

    def test_fresh_refresh_preserves_requested_subset(self):
        """Verify that fresh refresh preserves requested subset.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        service.claim.return_value = nullcontext(RefreshClaim())
        service.admit.return_value = nullcontext()
        service.publish.return_value = Release(
            "r2", MappingProxyType({"monthly": "v2"})
        )
        result = RefreshOrchestrator(service).execute(
            RefreshInput(products=("monthly",))
        )
        service.build.assert_called_once_with(("monthly",))
        service.publish.assert_called_once_with(service.build.return_value, None)
        self.assertFalse(result.replayed)
