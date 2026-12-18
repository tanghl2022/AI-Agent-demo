BEGIN;
DO $$ BEGIN
 IF current_database() <> 'wms_knowledge' THEN RAISE EXCEPTION 'Expected wms_knowledge'; END IF;
END $$;
ALTER TABLE public.kb_source ADD COLUMN IF NOT EXISTS original_name varchar(255),
 ADD COLUMN IF NOT EXISTS original_base64 text;
GRANT UPDATE(original_name,original_base64) ON public.kb_source TO wms_kb_app;
COMMIT;
