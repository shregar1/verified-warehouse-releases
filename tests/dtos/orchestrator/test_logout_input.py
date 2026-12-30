from unittest import TestCase

from dtos.orchestrator.accounts import LogoutInput
from tests.dtos.orchestrator.abstraction import IOrchestratorDTOTest


class LogoutInputTests(IOrchestratorDTOTest, TestCase):
    def test_session_never_serializes(self):
        actor = LogoutInput(session=b"private", external_expiry=80)
        self.assertEqual(actor.model_dump(), {"external_expiry": 80})
        self.assertNotIn("private", repr(actor))
