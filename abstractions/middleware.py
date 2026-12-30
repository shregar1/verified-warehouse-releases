"""Process requests with the active context.

Import MiddlewareLayer from abstractions.middleware.

Class:
    MiddlewareLayer: Process requests with the active context.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.middleware import MiddlewareLayer
    >>> MiddlewareLayer.__name__
    'MiddlewareLayer'
"""

from abstractions.abstraction import ILayer


class MiddlewareLayer(ILayer):
    """Process requests with the active context.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.middleware import MiddlewareLayer
        >>> MiddlewareLayer.__name__
        'MiddlewareLayer'
    """
