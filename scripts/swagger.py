"""Short-lived, paired Swagger UI for the local Alpha operator.

Import forward, create_ui, ROOT from scripts.swagger.

Class:
    None.

Method:
    forward(method, path, body, auth, context_headers) (Response): Forward swagger.
    create_ui(operator, host, code, clock=..., *, fingerprint=None) (Any): Create ui.

Var:
    ROOT (Any): Named value for root.
    ASSETS (Any): Named value for assets.
    logger (Logger): Logger for events emitted by this module.
    PAGE (str): Named value for page.
    CLIENT (str): Named value for client.

Example:
    >>> from scripts.swagger import forward
    >>> from inspect import signature
    >>> 'method' in signature(forward).parameters
    True
"""

import http.client
import json
import logging
import secrets
import socket
import threading
import uvicorn
from contextlib import closing
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders

from configurations.transport import local_tls
from constants.request_headers import FIELDS, parse_headers
from dependencies.exception import ExceptionDependency
from dependencies.utility import UtilityDependency
from middlewares.access import MAX_BODY
from middlewares.security import security_headers, validate_transport

ROOT = Path.home() / "Library/Application Support/Alpha"
ASSETS = ROOT / "swagger/node_modules/swagger-ui-dist"
logger = logging.getLogger(__name__)
PAGE = """<!doctype html><meta charset="utf-8"><title>Alpha · Local Swagger</title>
<link rel="stylesheet" href="/swagger-ui.css">
<style>body{font:16px system-ui;margin:0}header{padding:18px;background:#123047;color:white}
input,button{font:inherit;padding:6px}#msg{margin-left:16px}</style>
<header>Alpha · Local Swagger
<form id="pair"><label>One-time code <input type="password" autocomplete="off" required></label>
<button>Connect</button></form><span id="msg"></span></header><div id="swagger-ui"></div>
<script src="/swagger-ui-bundle.js"></script><script src="/client.js"></script>"""
CLIENT = """
const form = document.querySelector('#pair'), msg = document.querySelector('#msg');
const send = window.fetch.bind(window);
async function start(key) {
  form.hidden = true;
  msg.textContent = "Loading API…";
  try {
    const auth = {'X-Alpha-Session': key, 'X-Reference-ID': crypto.randomUUID()};
    const schema = await send('/openapi.json', {headers:auth});
    if (!schema.ok) throw Error("Session unavailable. Restart make swagger for a new code.");
    const spec = await schema.json();
    // The paired client supplies a fresh reference on each Execute.
    for (const operations of Object.values(spec.paths)) {
      for (const operation of Object.values(operations)) {
        if (operation.parameters) operation.parameters = operation.parameters.filter(
          p => p.in !== 'header' || !['x-reference-id','x-device-fingerprint'].includes(p.name.toLowerCase()));
      }
    }
    spec.paths['/refresh'].post.requestBody.content['application/json'].example =
      {products:['monthly_commercial_summary']};
    // Inject after Swagger has generated the displayed curl example.
    window.fetch = async (url, init={}) => {
      const target = new URL(url instanceof Request ? url.url : url, location.href);
      if (target.origin !== location.origin) throw Error("Local requests only");
      const headers = new Headers(init.headers || (url instanceof Request ? url.headers : {}));
      headers.set('X-Alpha-Session',key);
      headers.set('X-Reference-ID',crypto.randomUUID());
      msg.textContent = "Sending " + target.pathname;
      try {
        const res = await send(url,{...init,headers,redirect:'error'});
        msg.textContent = target.pathname + ' · HTTP ' + res.status +
          ' · Request ' + (res.headers.get('x-request-id') || 'did not reach Alpha');
        return res;
      } catch (e) {msg.textContent = 'Local request failed. Check the server.'; throw e;}
    };
    SwaggerUIBundle({spec,dom_id:'#swagger-ui',validatorUrl:null,deepLinking:true,
                     presets:[SwaggerUIBundle.presets.apis],showMutatedRequest:false});
    msg.textContent = 'Connected as operator · Local changes are live';
  } catch(e) {msg.textContent=e.message;form.hidden=false;}
}
form.onsubmit = async event => {
  event.preventDefault();
  const input=form.querySelector('input');
  try {
    const res=await send('/pair',{method:'POST',headers:{'X-Alpha-Code':input.value}});
    if (!res.ok) throw Error('Invalid or expired pairing code');
    const key=await res.text();
    sessionStorage.setItem('alpha-session',key);
    await start(key);
  } catch(e) {msg.textContent=e.message;} finally {input.value='';}
};
if (sessionStorage.getItem('alpha-session')) start(sessionStorage.getItem('alpha-session'));
"""


def forward(method, path, body, auth, context_headers):
    """Forward swagger.

    Args:
        method (str): HTTP verb for the operation.
        path (str | Path): Location of the target resource.
        body (Any): Payload supplied by the caller.
        auth (Any): Auth.
        context_headers (Any): Context headers.

    Returns:
        Response: Forward result.

    Raises:
        None.
    """
    context = local_tls()
    connection = (
        http.client.HTTPSConnection("127.0.0.1", 8000, timeout=120, context=context)
        if context
        else http.client.HTTPConnection("127.0.0.1", 8000, timeout=120)
    )
    with closing(connection) as conn:
        conn.request(
            method,
            path,
            body,
            {"Authorization": auth, "Content-Type": "application/json", **context_headers},
        )
        with conn.getresponse() as res:
            headers = {
                k: v
                for k, v in res.getheaders()
                if k.lower()
                in {
                    "content-type",
                    "idempotency-replayed",
                    "x-request-id",
                    "x-transaction-urn",
                    "x-transaction-id",
                    "x-reference-urn",
                    "x-reference-id",
                    "retry-after",
                }
            }
            return Response(res.read(), res.status, headers=headers)


def create_ui(operator, host, code, clock=monotonic, *, fingerprint=None):
    """Create ui.

    Args:
        operator (Any): Operator.
        host (str): Host.
        code (Any): Machine-readable code.
        clock (Callable): Time source used to evaluate expiry or elapsed time.
        fingerprint (str | None): Fingerprint.

    Returns:
        Any: Ui returned to the caller.

    Raises:
        None.
    """
    device = fingerprint or UtilityDependency("device_hmac").get().from_env().issue()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    session = secrets.token_urlsafe(32)
    started = clock()
    attempts = 0
    paired = False

    @app.middleware("http")
    async def protect(request, call_next):
        """Protect swagger.

        Args:
            request (Request): Incoming request and its scoped state.
            call_next (Callable): Next handler in the middleware chain.

        Returns:
            Any | Response: Protect result.

        Raises:
            None.
        """
        headers = request.headers
        if headers.get("host") != host or headers.get("origin", "http://" + host) != "http://" + host:
            return Response(status_code=403, headers=security_headers(request.scope))
        try:
            validate_transport(request.scope, headers, MAX_BODY)
        except HTTPException as exc:
            return Response(status_code=exc.status_code, headers=security_headers(request.scope))
        result = await call_next(request)
        result.headers.update(security_headers(request.scope))
        result.headers["Content-Security-Policy"] = (
            "default-src 'self'; connect-src 'self'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
        )
        return result

    @app.get("/docs")
    async def docs():
        """Return docs.

        Args:
            None.

        Returns:
            HTMLResponse: Docs result.

        Raises:
            None.
        """
        return HTMLResponse(PAGE)

    @app.get("/client.js")
    async def client():
        """Return client.

        Args:
            None.

        Returns:
            Response: Client result.

        Raises:
            None.
        """
        return Response(CLIENT, media_type="text/javascript")

    @app.get("/swagger-ui-bundle.js")
    @app.get("/swagger-ui.css")
    async def asset(request: Request):
        """Return asset.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            FileResponse: Asset result.

        Raises:
            None.
        """
        return FileResponse(ASSETS / request.url.path[1:])

    @app.post("/pair")
    async def pair(request: Request):
        """Pair swagger.

        Args:
            request (Request): Incoming request and its scoped state.

        Returns:
            Response: Pair result.

        Raises:
            HTTPException: The operation reports HTTP exception.
        """
        nonlocal attempts, paired
        attempts += 1
        if (
            paired
            or attempts > 5
            or clock() - started >= 300
            or not secrets.compare_digest(
                request.headers.get("x-alpha-code", "").encode(), code.encode()
            )
        ):
            raise ExceptionDependency.create(HTTPException, 403)
        paired = True
        return Response(session, media_type="text/plain")

    @app.api_route("/{path:path}", methods=["GET", "POST", "DELETE"])
    async def proxy(path: str, request: Request):
        """Proxy swagger.

        Args:
            path (str): Location of the target resource.
            request (Request): Incoming request and its scoped state.

        Returns:
            Any: Response returned to the caller.

        Raises:
            HTTPException: The operation reports HTTP exception. When error evaluates to true. When len(body) + len(chunk) > MAX_BODY evaluates to true. When the underlying operation raises (OSError, http.client.HTTPException).
        """
        if (
            not paired
            or clock() - started >= 3600
            or not secrets.compare_digest(
                request.headers.get("x-alpha-session", "").encode(), session.encode()
            )
        ):
            raise ExceptionDependency.create(HTTPException, 401)
        incoming = MutableHeaders(raw=list(request.headers.raw))
        incoming.setdefault("X-Device-Fingerprint", device)
        _, error = parse_headers(incoming)
        if error:
            raise ExceptionDependency.create(HTTPException, 400, error)
        context_headers = {name: incoming[name] for name, _, _ in FIELDS if name in incoming}
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY:
                raise ExceptionDependency.create(HTTPException, 413)
            body.extend(chunk)
        auth = request.headers.get("authorization", "Bearer " + operator)
        status = 502
        try:
            raw = request.scope["raw_path"].decode("ascii")
            response = await run_in_threadpool(
                forward, request.method, raw, bytes(body), auth, context_headers
            )
            status = response.status_code
            logger.info("urn=%s", response.headers.get("x-transaction-urn", "-"))
            return response
        except (OSError, http.client.HTTPException) as error:
            logger.error("Local API unavailable error=%s", type(error).__name__)
            raise ExceptionDependency.create(HTTPException, 502, "Local API unavailable") from error
        finally:
            logger.info("Swagger method=%s status=%d", request.method, status)

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not all((ASSETS / f).is_file() for f in ("swagger-ui-bundle.js", "swagger-ui.css")):
        raise SystemExit("Install local assets with make swagger-assets")
    operator = json.loads((ROOT / "credentials.json").read_text())["WAREHOUSE_OPERATOR_TOKEN"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:%d" % sock.getsockname()[1]
        code = secrets.token_hex(8)
        server = uvicorn.Server(
            uvicorn.Config(
                create_ui(
                    operator, host, code, fingerprint=(ROOT / "swagger-device").read_text().strip()
                ),
                access_log=False,
                proxy_headers=False,
            )
        )
        print(f"http://{host}/docs  One-time code (5 min): {code}", flush=True)
        timer = threading.Timer(3600, lambda: setattr(server, "should_exit", True))
        timer.start()
        try:
            server.run(sockets=[sock])
        finally:
            timer.cancel()
