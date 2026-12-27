from constants.layer.abstraction import ILayerConstant


class Orchestrator(ILayerConstant):
    UPLOAD = "UPLOAD"
    PRODUCT_LIST = "PRODUCT_LIST"
    PRODUCT_FETCH = "PRODUCT_FETCH"
    RELEASE_FETCH = "RELEASE_FETCH"
    RUN_CREATE = "RUN_CREATE"
    RUN_FETCH = "RUN_FETCH"
    RUN_LIST = "RUN_LIST"
    MAINTENANCE_CREATE = "MAINTENANCE_CREATE"

    @property
    def entity(self) -> str:
        return type(self).__name__
