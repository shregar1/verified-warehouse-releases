"""Provide common behavior for the DTO layer.

Import DTOLayer from abstractions.dto.

Class:
    DTOLayer: Provide common behavior for the DTO layer.

Method:
    None.

Var:
    None.

Example:
    >>> from abstractions.dto import DTOLayer
    >>> from inspect import signature
    >>> 'data' in signature(DTOLayer.validate_request).parameters
    True
"""

from abc import abstractmethod
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, model_validator

from abstractions.abstraction import ILayer


class DTOLayer(BaseModel, ILayer):
    """Provide common behavior for the DTO layer.

    Attributes:
        model_config (ConfigDict): Pydantic settings applied when validating and serializing this model.
        entity (str): Name used to identify the component within its layer.

    Methods:
        validate_request(data, handler) (Any): Validate request.
        build(**kwargs) (Self): Construct a validated instance from the supplied fields.

    Example:
        >>> from abstractions.dto import DTOLayer
        >>> from inspect import signature
        >>> 'data' in signature(DTOLayer.validate_request).parameters
        True
    """
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="wrap")
    @classmethod
    def validate_request(cls, data, handler):
        """Validate request.

        Args:
            data (Any): Input data for this operation.
            handler (Callable): Callable that processes the supplied input.

        Returns:
            Any: Validated request value.

        Raises:
            None.
        """
        with cls.step(__name__, f"dto.{cls.__name__}"):
            return handler(data)

    @classmethod
    def build(cls, **kwargs: Any) -> Self:
        """Construct a validated instance from the supplied fields.

        Args:
            kwargs (Any): Additional keyword arguments.

        Returns:
            Self: Build result for DTOLayer.

        Raises:
            None.
        """
        return cls(**kwargs)

    @property
    @abstractmethod
    def entity(self) -> str:
        """Return the name used to identify this component in its layer.

        Args:
            None.

        Returns:
            str: Layer entity name.

        Raises:
            None.
        """
        pass
