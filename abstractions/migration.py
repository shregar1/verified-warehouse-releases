"""Shared context for migration implementations.

Import MigrationLayer from abstractions.migration.

Class:
    MigrationLayer: Shared context for migration implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.migration import MigrationLayer
    >>> MigrationLayer.__name__
    'MigrationLayer'
"""

from abstractions.abstraction import ILayer


class MigrationLayer(ILayer):
    """Shared context for migration implementations.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.migration import MigrationLayer
        >>> MigrationLayer.__name__
        'MigrationLayer'
    """
