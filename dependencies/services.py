from fastapi import Request


def accounts(request: Request):
    return request.app.state.services.accounts


def releases(request: Request):
    return request.app.state.services.releases
