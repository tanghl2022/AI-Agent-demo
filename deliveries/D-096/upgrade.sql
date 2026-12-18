BEGIN;
DO $$ BEGIN
 IF current_database() <> 'wms_knowledge' THEN RAISE EXCEPTION 'Expected wms_knowledge'; END IF;
END $$;
CREATE TABLE IF NOT EXISTS public.kb_feedback(
 id varchar(36) PRIMARY KEY, tenant varchar(64) NOT NULL, warehouse varchar(64) NOT NULL,
 author text NOT NULL, question varchar(300) NOT NULL, vote text NOT NULL CHECK(vote IN ('helpful','missing')),
 created timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP, resolved_by text, resolved_at timestamptz);
CREATE INDEX IF NOT EXISTS kb_feedback_open ON public.kb_feedback(tenant,warehouse,created,id)
 WHERE resolved_by IS NULL AND vote='missing';
REVOKE ALL ON public.kb_feedback FROM PUBLIC;
GRANT SELECT,INSERT,UPDATE(resolved_by,resolved_at) ON public.kb_feedback TO wms_kb_app;
COMMIT;
