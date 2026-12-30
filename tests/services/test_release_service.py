from unittest import TestCase
from unittest.mock import Mock

from dtos.service.releases import RefreshCommand
from exceptions.app import InvalidProducts, RefreshBusy
from services.releases import ReleaseService
from tests.services.abstraction import IServiceTest


class ReleaseServiceTests(IServiceTest, TestCase):
    def test_admission_rejects_unknown_and_releases_lock_after_failure(self):
        service = ReleaseService(
            Mock(), lambda: 0, product_repository=Mock(products={"monthly": Mock()})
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
