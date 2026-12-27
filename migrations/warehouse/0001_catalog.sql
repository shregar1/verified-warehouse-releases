-- compatible-with: 1
-- Rules for every table here and in later scripts (DuckDB 1.4.4):
-- Only the pointer, active_release, has a key. A duplicate key fails at COMMIT, which ends the process.
-- A table has at most one CHECK over several columns. With two that share a column, an UPDATE that sets only
-- some of their columns invalidates the database.
-- A CHECK passes when it evaluates to NULL, so every rule is written to refuse NULL.
CREATE TABLE source_snapshot (id VARCHAR NOT NULL, kind VARCHAR NOT NULL CHECK (kind IN ('FIXTURE', 'TPCH')),
    scale DOUBLE NOT NULL CHECK (scale > 0), created_at TIMESTAMP NOT NULL);
CREATE TABLE active_release (
    slot INTEGER PRIMARY KEY CHECK (slot = 1), release_id VARCHAR, sequence BIGINT NOT NULL,
    epoch BIGINT NOT NULL, token BIGINT NOT NULL, moved_by VARCHAR, holder VARCHAR,
    heartbeat_at TIMESTAMP, updated_at TIMESTAMP,
    CHECK ((release_id IS NULL) = (moved_by IS NULL)
       AND coalesce(moved_by, 'RELEASE_COORDINATOR') = 'RELEASE_COORDINATOR'));
INSERT INTO active_release VALUES (1, NULL, 0, 0, 0, NULL, NULL, NULL, NULL);
CREATE TABLE artifact (
    id VARCHAR NOT NULL CHECK (regexp_full_match(id, 'artifact_[0-9a-f]{32}')), product VARCHAR NOT NULL,
    product_squad VARCHAR NOT NULL, builder_squad VARCHAR NOT NULL, built_by VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL, contract VARCHAR NOT NULL CHECK (regexp_full_match(contract, '[0-9a-f]{64}')),
    engine VARCHAR NOT NULL, inputs VARCHAR NOT NULL, run_urn VARCHAR NOT NULL, build_ms BIGINT NOT NULL,
    created_at TIMESTAMP NOT NULL, dropped_at TIMESTAMP,
    CHECK (builder_squad = product_squad
       AND built_by NOT IN ('CONTRACT_VERIFIER', 'RELEASE_COORDINATOR', 'JANITOR', 'ANALYST')));
CREATE TABLE evidence (
    artifact_id VARCHAR NOT NULL, product VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
    contract VARCHAR NOT NULL, engine VARCHAR NOT NULL, built_by VARCHAR NOT NULL, verified_by VARCHAR NOT NULL,
    schema_ok BOOLEAN NOT NULL, grain_ok BOOLEAN NOT NULL, reconciled BOOLEAN NOT NULL,
    row_count BIGINT NOT NULL, fingerprint VARCHAR NOT NULL, run_urn VARCHAR NOT NULL,
    verified_at TIMESTAMP NOT NULL,
    CHECK (verified_by = 'CONTRACT_VERIFIER' AND verified_by <> built_by
       AND schema_ok AND grain_ok AND reconciled AND row_count >= 0));
CREATE TABLE release (
    id VARCHAR NOT NULL CHECK (regexp_full_match(id, '[0-9a-f]{32}')),
    sequence BIGINT NOT NULL CHECK (sequence > 0), base_id VARCHAR, artifacts VARCHAR NOT NULL,
    run_urn VARCHAR NOT NULL, epoch BIGINT NOT NULL,
    published_by VARCHAR NOT NULL CHECK (published_by = 'RELEASE_COORDINATOR'),
    published_at TIMESTAMP NOT NULL, retired_at TIMESTAMP);
CREATE TABLE run (
    urn VARCHAR NOT NULL, kind VARCHAR NOT NULL, status VARCHAR NOT NULL, requested_by VARCHAR NOT NULL,
    requester_type VARCHAR NOT NULL, agent VARCHAR, squad VARCHAR, products VARCHAR NOT NULL,
    force BOOLEAN NOT NULL, request_key VARCHAR, request_digest VARCHAR, boot_id VARCHAR NOT NULL,
    base_id VARCHAR, release_id VARCHAR, attempts INTEGER NOT NULL, error_code VARCHAR, detail VARCHAR,
    created_at TIMESTAMP NOT NULL, finished_at TIMESTAMP,
    CHECK (kind IN ('RELEASE', 'PRUNE', 'BACKUP', 'INTEGRITY')
       AND status IN ('RUNNING', 'PUBLISHED', 'UNCHANGED', 'SUCCEEDED', 'FAILED')
       AND (status = 'PUBLISHED') = (release_id IS NOT NULL)
       AND (status = 'RUNNING') = (finished_at IS NULL)
       AND (status = 'FAILED') = (error_code IS NOT NULL)
       AND (status NOT IN ('PUBLISHED', 'UNCHANGED') OR kind = 'RELEASE')
       AND (status <> 'SUCCEEDED' OR kind <> 'RELEASE')));
CREATE TABLE run_product (
    run_urn VARCHAR NOT NULL, product VARCHAR NOT NULL, product_squad VARCHAR NOT NULL,
    requested BOOLEAN NOT NULL, requester_is_admin BOOLEAN NOT NULL, requester_squad VARCHAR,
    action VARCHAR NOT NULL, artifact_id VARCHAR,
    CHECK (action IN ('PLANNED', 'BUILT', 'REUSED')
       AND (NOT requested OR requester_is_admin OR coalesce(requester_squad, '') = product_squad)));
