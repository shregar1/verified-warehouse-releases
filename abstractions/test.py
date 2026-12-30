"""Shared context for test implementations.

Import TestLayer from abstractions.test.

Class:
    TestLayer: Shared context for test implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.test import TestLayer
    >>> TestLayer.__name__
    'TestLayer'
"""

from abstractions.abstraction import ILayer


class TestLayer(ILayer):
    """Shared context for test implementations.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.test import TestLayer
        >>> TestLayer.__name__
        'TestLayer'
    """
