## Decision
Run a normal DuckDB checkpoint on the ASGI shutdown event. Uvicorn skips this event on forced exit. Retain caller ownership of the database and keep crash recovery unchanged.
