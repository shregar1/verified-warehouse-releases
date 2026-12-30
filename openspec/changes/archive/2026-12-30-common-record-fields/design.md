Migrate local databases transactionally and provide explicit migrations for managed stores. Keep product schemas at the HTTP boundary unchanged. Preserve hard removal for credentials and quotas. Use UTC timestamps and independent request and record identifiers.

The HTTP adapter wraps existing payloads once. Middleware and controller failures use the same error builder. Services throw exceptions from exceptions/app without HTTP dependencies. Named user IDs and UUIDs come from the verified session. SQLite migration rejects unmapped legacy roles atomically.
