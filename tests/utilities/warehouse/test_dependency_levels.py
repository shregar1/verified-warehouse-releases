"""Test dependency levels behavior.

Run these cases with python -m unittest tests.utilities.warehouse.test_dependency_levels.

Class:
    DependencyLevelsTests: Exercise dependency levels behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from types import SimpleNamespace
from unittest import TestCase

from tests.utilities.warehouse.abstraction import IWarehouseUtilityTest
from utilities.warehouse.plan import dependency_levels


class DependencyLevelsTests(IWarehouseUtilityTest, TestCase):
    """Exercise dependency levels behavior.

    Attributes:
        None.

    Methods:
        test_cycle_fails_before_any_level_is_returned() (None): Verify that cycle fails before any level is returned.

    Example:
        None.
    """

    def test_cycle_fails_before_any_level_is_returned(self):
        """Verify that cycle fails before any level is returned.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        graph = {
            "independent": SimpleNamespace(dependencies=()),
            "cycle": SimpleNamespace(dependencies=("cycle",)),
        }
        with self.assertRaises(ValueError):
            next(dependency_levels(graph))
