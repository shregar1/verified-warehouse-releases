BEGIN;
CREATE TABLE IF NOT EXISTS public.alpha_audit (
    logged_at timestamptz NOT NULL DEFAULT now(),
    request_urn text NOT NULL,
    phase text NOT NULL,
    method text NOT NULL,
    route text NOT NULL,
    actor text,
    role text,
    status integer,
    elapsed_ms bigint,
    PRIMARY KEY (request_urn, phase)
);
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='alpha_audit' AND column_name='request_urn') THEN
        ALTER TABLE public.alpha_audit RENAME COLUMN urn TO request_urn;
    END IF;
END $$;
ALTER TABLE public.alpha_audit
    ADD COLUMN IF NOT EXISTS urn uuid NOT NULL DEFAULT gen_random_uuid(),
    ADD COLUMN IF NOT EXISTS created_at timestamptz,
    ADD COLUMN IF NOT EXISTS updated_at timestamptz,
    ADD COLUMN IF NOT EXISTS is_deleted boolean NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS metadata jsonb NOT NULL DEFAULT '{}'::jsonb CHECK(jsonb_typeof(metadata)='object');
UPDATE public.alpha_audit SET created_at=coalesce(created_at,logged_at),
    updated_at=coalesce(updated_at,logged_at) WHERE created_at IS NULL OR updated_at IS NULL;
ALTER TABLE public.alpha_audit
    ALTER COLUMN created_at SET DEFAULT now(), ALTER COLUMN created_at SET NOT NULL,
    ALTER COLUMN updated_at SET DEFAULT now(), ALTER COLUMN updated_at SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS alpha_audit_urn ON public.alpha_audit(urn);
CREATE OR REPLACE FUNCTION public.alpha_touch_audit() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at = clock_timestamp();
    RETURN NEW;
END $$;
DROP TRIGGER IF EXISTS alpha_audit_touch ON public.alpha_audit;
CREATE TRIGGER alpha_audit_touch BEFORE UPDATE ON public.alpha_audit
FOR EACH ROW EXECUTE FUNCTION public.alpha_touch_audit();
COMMIT;
