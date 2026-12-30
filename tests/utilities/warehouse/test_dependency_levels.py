from types import SimpleNamespace
from unittest import TestCase

from utilities.warehouse.plan import dependency_levels


class DependencyLevelsTests(TestCase):
    def test_cycle_fails_before_any_level_is_returned(self):
        graph = {
            "independent": SimpleNamespace(dependencies=()),
            "cycle": SimpleNamespace(dependencies=("cycle",)),
        }
        with self.assertRaises(ValueError):
            next(dependency_levels(graph))
