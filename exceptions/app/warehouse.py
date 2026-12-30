from exceptions.app import ApplicationError


class ContractError(ApplicationError):
    key = "CONTRACT_ERROR"


class PublicationError(ApplicationError):
    key = "PUBLICATION_ERROR"


class StaleRelease(PublicationError):
    key = "STALE_RELEASE"
