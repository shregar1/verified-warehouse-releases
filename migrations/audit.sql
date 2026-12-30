CREATE TABLE IF NOT EXISTS public.alpha_audit (
    logged_at timestamptz NOT NULL DEFAULT now(),
    urn text NOT NULL,
    phase text NOT NULL,
    method text NOT NULL,
    route text NOT NULL,
    actor text,
    role text,
    status integer,
    elapsed_ms bigint,
    PRIMARY KEY (urn, phase)
);
