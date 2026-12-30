from fastapi import Request

from abstractions.abstraction import ILayer


@ILayer.step(__name__, "dependencies.accounts")
def accounts(request: Request):
    return request.app.state.services.accounts


@ILayer.step(__name__, "dependencies.releases")
def releases(request: Request):
    return request.app.state.services.releases
