"""Keep request context separate from persisted row fields.

Import ModelLayer from abstractions.model.

Class:
    ModelLayer: Keep request context separate from persisted row fields.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.model import ModelLayer
    >>> ModelLayer.__name__
    'ModelLayer'
"""

from abstractions.abstraction import ILayer


class ModelLayer(ILayer):
    """Keep request context separate from persisted row fields.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from abstractions.model import ModelLayer
        >>> ModelLayer.__name__
        'ModelLayer'
    """
