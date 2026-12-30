"""Select and construct model implementations.

Import ModelFactory from factories.model. Resolve registered implementations through the corresponding dependency.

Class:
    ModelFactory: Select and construct model implementations.

Method:
    None.

Var:
    None.

Example:
    >>> from factories.model import ModelFactory
    >>> from inspect import signature
    >>> 'key' in signature(ModelFactory.get_class).parameters
    True
"""

from types import MappingProxyType

from constants.model import Model
from factories.abstraction import IFactory
from models.identity import Identity
from models.product import Product
from models.record import Record
from models.release import Candidate, Release


class ModelFactory(IFactory):
    """Select and construct model implementations.

    Attributes:
        registry (MappingProxyType): Mapping from supported keys to their implementations.

    Methods:
        get_class(key) (type): Look up the implementation type registered for the supplied key.

    Example:
        >>> from factories.model import ModelFactory
        >>> from inspect import signature
        >>> 'key' in signature(ModelFactory.get_class).parameters
        True
    """
    registry = MappingProxyType(
        {
            Model.IDENTITY: Identity,
            Model.RECORD: Record,
            Model.PRODUCT: Product,
            Model.CANDIDATE: Candidate,
            Model.RELEASE: Release,
        }
    )

    def __init__(self, overrides=None):
        """Initialize ModelFactory with overrides.

        Args:
            overrides (Mapping | None): Explicit replacements for the default providers.

        Returns:
            None.

        Raises:
            TypeError: Incompatible model for key.
        """
        self._classes = dict(self.registry)
        for key, model in (overrides or {}).items():
            if not issubclass(model, self.registry[key]):
                raise TypeError(f"Incompatible model for {key}")
            self._classes[key] = model

    def get_class(self, key: Model) -> type:
        """Look up the implementation type registered for the supplied key.

        Args:
            key (Model): Lookup key for the requested entry.

        Returns:
            type: Registered implementation type.

        Raises:
            None.
        """
        with self.step(__name__, "model.get_class", model=key):
            return self._classes[key]
