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
uv run --locked python -m unittest -v test_access test_server
make adversarial
```

The simulation exercises all ten operations and uses a simulated clock
for spaced refreshes. The separate stress test uses production timing.
