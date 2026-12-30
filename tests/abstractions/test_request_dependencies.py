"""Test request dependencies behavior.

Run these cases with python -m unittest tests.abstractions.test_request_dependencies.

Class:
    RequestDependenciesTests: Exercise request dependencies behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from abstractions.dependency import RequestDependencies
from tests.abstractions.abstraction import IAbstractionTest


class RequestDependenciesTests(IAbstractionTest, TestCase):
    """Exercise request dependencies behavior.

    Attributes:
        None.

    Methods:
        test_same_binding_is_cached_only_within_one_request() (None): Verify that same binding is cached only within one request.

    Example:
        None.
    """

    def test_same_binding_is_cached_only_within_one_request(self):
        """Verify that same binding is cached only within one request.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        dependency = Mock()
        dependency.resolve.side_effect = lambda *a, **k: object()
        first = RequestDependencies({})
        repo = first.resolve(dependency, None, {"path": "a"})
        self.assertIs(first.resolve(dependency, None, {"path": "a"}), repo)
        self.assertIsNot(first.resolve(dependency, None, {"path": "b"}), repo)
        self.assertIsNot(
            RequestDependencies({}).resolve(dependency, None, {"path": "a"}), repo
        )
