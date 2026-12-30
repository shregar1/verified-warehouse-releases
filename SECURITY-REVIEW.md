# Warehouse origin security

The four review findings have application-level controls. Alpha has no
tracked Cloudflare deployment. Live DNS, Access, Tunnel, TLS, WAF and
cache policies were neither inspected nor changed.

## Origin controls

| Finding | Protection | Regression check |
| --- | --- | --- |
| A local tunnel could forward to an open server | Startup now requires a reader service credential, including on loopback. Forwarded headers never grant access. Only liveness and login are public. | Missing credentials abort before database initialization. Unauthorized requests are rejected before their body is read. |
| A reader could publish a release | A distinct operator credential or operator session is required for refresh and user administration. Self-registration is disabled. | Reader writes return 403. Logout, expiration and user removal invalidate sessions. |
| Sequential builds and oversized requests were unlimited | Bounded rolling request, authentication and build budgets, concurrent work limits, body timeout, declared and streamed size checks and bounded product lists. | Tests cover 413, 422 and 429, a retry after the window resets and competing refreshes. |
| Health and errors disclosed details and responses could be cached | Public health reports only liveness. Validation and warehouse errors omit supplied values and exception text. Application responses carry `Cache-Control: no-store`. | Tests check health, failures, validation, authentication and cache headers. |

## Credentials

Use independent high-entropy service tokens. Store them in a secret manager
and rotate them on restart. Prefer individual accounts for people. Sessions
use 32 random bytes, expire after eight hours and are stored as SHA-256
digests. Passwords use scrypt with a random 16-byte salt per account. The
SQLite sidecar has owner-only permissions. Restrict the containing directory,
offline backups and server logs to trusted operators. See the
[API and migration guide](README.md#run-the-server).

## Before exposing a Cloudflare hostname

- Keep the worker on loopback and route only the intended hostname through
  the tunnel. Deny unmatched ingress and prevent direct external origin access.
- Require Cloudflare Access at the edge. Use an operator-only policy on
  refresh and user administration. Preserve the application's bearer header.
  If health checks need a separate route, restrict it to monitoring clients.
- Require HTTPS for clients and verified TLS on remote origin connections.
  Apply identity-aware edge rate limits and connection, upload and timeout
  limits. The origin budgets are shared by all users and reset on restart.
- Bypass edge caching for the API, including login, health and errors. Verify
  the effective settings, access decisions and WAF events at deployment.
  Application tests cannot establish those settings.

## Verification

```sh
uv run --locked python -m unittest -v tests.middlewares.test_access tests.controllers.api.v1.test_server tests.services.test_extended_security
make adversarial
```

The simulation exercises all ten operations and uses a simulated clock
for spaced refreshes. The separate stress test uses production timing.

## Lattice Pi comparison for the migrated origin

The active FastAPI chain uses the following controls. Tests in
`tests/configurations/test_origin_policy.py`, `tests/middlewares/test_access.py`, `tests/controllers/api/v1/test_server.py`,
`tests/scripts/test_swagger.py` and `tests/utilities/test_tracing.py` exercise these boundaries.

| Lattice Pi concern | Alpha implementation |
| --- | --- |
| Request context, transaction and staff audit | Server-generated request ID, elapsed time, matched route, verified actor and role, status and correlated worker events in the private service log. No request bodies or tokens. |
| Response security and exceptions | No-store, nosniff, frame denial, no-referrer, HSTS on HTTPS, sanitized HTTP and validation errors. |
| Path, payload and framing | No control characters, duplicate lengths or ambiguous encodings. Both declared and streamed bodies are bounded, with a deadline on origin reads. |
| Authentication and authorization | Every registered controller declares a role via a decorator. The same registry drives authorization and OpenAPI. Named sessions expire and can be revoked. Distinct reader and operator service tokens are also supported. |
| Access policies | Optional startup CIDR allow and deny lists and blocked usernames. A deny takes priority. No proxy-derived client IPs. Agent credentials and WebSockets are refused. |
| Quotas and concurrency | Global rolling budgets, named-user and peer limits, limited password hashing, batches of at most two refreshes with disjoint requested targets, one coordinator with bounded connections. |
| Health and monitoring | Minimal public health and private supervised readiness and backup checks. No public metrics or administration route. |

## Extended origin controls

The server can also verify external reader JWTs and decrypt Lattice-compatible
request envelopes. Optional Redis quotas and MongoDB blocks run alongside the
in-process limits and local policy. A PostgreSQL sink records request admission
and completion. The [configuration guide](OPERATIONS.md#extended-origin-controls)
describes the trust inputs, role restrictions and failure modes.

Controller responses omit secret fields and redact common payment card, SSN,
private key and token patterns. The login response allows only its three
contract fields. These checks are heuristic. Sample data still requires access
controls. Username constraints, declared product names and parameterized
database queries limit accepted inputs. Passwords are opaque to query filters.

The local deployment can run without external services. Agent access, uploads,
tenant management and WebSockets are outside Alpha's API. No external edge
settings are provisioned by starting the coordinator.
