"""Test release service behavior.

Run these cases with python -m unittest tests.services.test_release_service.

Class:
    ReleaseServiceTests: Exercise release service behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from threading import Lock
from unittest import TestCase
from unittest.mock import Mock

from dtos.service.releases import RefreshCommand
from exceptions.app import InvalidProducts, RefreshBusy
from services.releases import ReleaseService
from tests.services.abstraction import IServiceTest


class ReleaseServiceTests(IServiceTest, TestCase):
    """Exercise release service behavior.

    Attributes:
        None.

    Methods:
        test_admission_rejects_unknown_and_releases_lock_after_failure() (None): Verify that admission rejects unknown and releases lock after failure.
        test_batch_drains_before_prune_and_reopens_after_failure() (None): Verify that batch drains before prune and reopens after failure.

    Example:
        None.
    """

    def test_admission_rejects_unknown_and_releases_lock_after_failure(self):
        """Verify that admission rejects unknown and releases lock after failure.

        Args:
            None.

        Returns:
            None.

        Raises:
            RuntimeError: Interrupted.
        """
        service = ReleaseService(
            Mock(admission_lock=Lock(), active_refreshes=set(), batch_full=False),
            lambda: 0,
            product_repository=Mock(products={"monthly": Mock()}),
        )
        with (
            self.assertRaises(InvalidProducts),
            service.admit(RefreshCommand(products=("unknown",))),
        ):
            self.fail("invalid refresh admitted")
        valid = RefreshCommand(products=("monthly",))
        with self.assertRaises(RuntimeError), service.admit(valid):
            with self.assertRaises(RefreshBusy), service.admit(valid):
                self.fail("second refresh admitted")
            raise RuntimeError("interrupted")
        with service.admit(valid):
            self.assertEqual(len(service.builds.times), 2)

    def test_batch_drains_before_prune_and_reopens_after_failure(self):
        """Verify that batch drains before prune and reopens after failure.

        Args:
            None.

        Returns:
            None.

        Raises:
            RuntimeError: Interrupted.
        """
        owner = Mock(admission_lock=Lock(), active_refreshes=set(), batch_full=False)
        products = Mock(products=dict.fromkeys(("sales", "shipping", "monthly")))
        first, second = [
            ReleaseService(owner, lambda: 0, product_repository=products) for _ in range(2)
        ]
        with first.admit(RefreshCommand(products=("sales",))):
            with self.assertRaises(RuntimeError), second.admit(RefreshCommand(products=("shipping",))):
                raise RuntimeError("interrupted")
            with self.assertRaises(RefreshBusy), second.admit(RefreshCommand(products=("monthly",))):
                self.fail("a third writer bypassed the batch limit")
            owner.prune.assert_called_once()
        with second.admit(RefreshCommand(products=())):
            self.assertEqual(owner.prune.call_count, 2)
        self.assertFalse(owner.active_refreshes)
