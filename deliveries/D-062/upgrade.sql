-- Run as database owner in wms_agent only.
BEGIN;
DO $$ BEGIN
 IF current_database() <> 'wms_agent' THEN
    RAISE EXCEPTION 'Expected wms_agent';
 END IF;
END $$;
CREATE TABLE IF NOT EXISTS public.agent_activity (
 trace uuid PRIMARY KEY,
 tenant text NOT NULL,
 warehouse text NOT NULL,
 started_at timestamptz NOT NULL,
 payload jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS agent_activity_window
 ON public.agent_activity (tenant, warehouse, started_at DESC);
REVOKE ALL ON public.agent_activity FROM PUBLIC;
GRANT SELECT, INSERT ON public.agent_activity TO wms_agent_app;
COMMIT;
