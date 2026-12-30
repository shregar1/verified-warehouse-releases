"""Share tracing across application and HTTP exceptions.

Import ExceptionLayer from abstractions.exception.

Class:
    ExceptionLayer: Share tracing across application and HTTP exceptions.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.exception import ExceptionLayer
    >>> ExceptionLayer.__name__
    'ExceptionLayer'
"""

from abstractions.abstraction import ILayer


class ExceptionLayer(ILayer):
    """Share tracing across application and HTTP exceptions.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.exception import ExceptionLayer
        >>> ExceptionLayer.__name__
        'ExceptionLayer'
    """
