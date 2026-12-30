"""Define releases repository dtos types.

Import ReplayKey, StoredReplay from dtos.repository.releases.

Class:
    ReplayKey: Describe the fields carried by ReplayKey.
    StoredReplay: Describe the fields carried by StoredReplay.

Method:
    None.

Var:
    None.

Example:
    >>> from dtos.repository.releases import ReplayKey
    >>> 'scope_hash' in ReplayKey.model_fields
    True
"""

from dataclasses import dataclass

from dtos.repository.abstraction import IRepositoryDTO
from models.release import Release


class ReplayKey(IRepositoryDTO):
    """Describe the fields carried by ReplayKey.

    Attributes:
        scope_hash (str): Scope hash.
        request_hash (str): Request hash.

    Methods:
        None.

    Example:
        >>> from dtos.repository.releases import ReplayKey
        >>> 'scope_hash' in ReplayKey.model_fields
        True
    """
    scope_hash: str
    request_hash: str


@dataclass(frozen=True, slots=True)
class StoredReplay:
    """Describe the fields carried by StoredReplay.

    Attributes:
        request_hash (str): Request hash.
        release (Release): Published snapshot used for this operation.

    Methods:
        None.

    Example:
        >>> from dtos.repository.releases import StoredReplay
        >>> 'request_hash' in StoredReplay.__dataclass_fields__
        True
    """
    request_hash: str
    release: Release
