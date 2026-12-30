"""Define release models types.

Import Release, Candidate from models.release.

Class:
    Release: Associate a published release identifier with its immutable product manifest.
    Candidate: Hold staged artifact names and the base release required for publication.

Method:
    None.

Var:
    None.

Example:
    >>> from models.release import Release
    >>> from types import MappingProxyType
    >>> release = Release("r1", MappingProxyType({}))
    >>> release.id
    'r1'
"""

from dataclasses import dataclass
from types import MappingProxyType

from models.abstraction import IModel


@dataclass(frozen=True)
class Release(IModel):
    """Associate a published release identifier with its immutable product manifest.

    Attributes:
        id (str | None): Id.
        artifacts (MappingProxyType): Product names mapped to their physical versions.

    Methods:
        None.

    Example:
        >>> from models.release import Release
        >>> from types import MappingProxyType
        >>> release = Release("r1", MappingProxyType({}))
        >>> release.id
        'r1'
    """
    id: str | None
    artifacts: MappingProxyType


@dataclass(frozen=True)
class Candidate(IModel):
    """Hold staged artifact names and the base release required for publication.

    Attributes:
        base_id (str | None): Release from which the candidate was built.
        artifacts (MappingProxyType): Product names mapped to their physical versions.

    Methods:
        None.

    Example:
        >>> from models.release import Candidate
        >>> Candidate.__name__
        'Candidate'
    """
    base_id: str | None
    artifacts: MappingProxyType
