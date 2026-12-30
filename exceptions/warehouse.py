class ContractError(RuntimeError):
    pass


class PublicationError(RuntimeError):
    pass


class StaleRelease(PublicationError):
    pass
