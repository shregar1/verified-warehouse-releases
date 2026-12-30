from dtos.abstraction import IDTO
from dtos.response.payloads import Release


class ProductInput(IDTO):
    name: str


class RefreshInput(IDTO):
    products: tuple[str, ...]


class RefreshResult(IDTO):
    release: Release
    replayed: bool
