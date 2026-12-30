"""Define the common interface for configurations.

Extend IConfiguration when adding implementations to configurations.

Class:
    IConfiguration: Define the shared configuration contract.

Method:
    None.

Var:
    None.

Example:
    >>> from configurations.abstraction import IConfiguration
    >>> IConfiguration.__name__
    'IConfiguration'
"""

from abstractions.configuration import ConfigurationLayer


class IConfiguration(ConfigurationLayer):
    """Define the shared configuration contract.

    Attributes:
        None.

    Methods:
        None.

    Example:
        >>> from configurations.abstraction import IConfiguration
        >>> IConfiguration.__name__
        'IConfiguration'
    """
