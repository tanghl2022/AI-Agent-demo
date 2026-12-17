BEGIN;
LOCK TABLE kb_version,kb_chunk IN ACCESS EXCLUSIVE MODE;
ALTER TABLE kb_version ADD COLUMN body text;
UPDATE kb_version v SET body=c.items::text FROM (SELECT tenant,warehouse,base_id,title,rev,
 jsonb_agg(jsonb_strip_nulls(jsonb_build_object('page',page_no,'text',content,'enabled',enabled,
 'section',section_path,'kind',chunk_kind,'parent',parent_no)) ORDER BY seq) AS items
 FROM kb_chunk GROUP BY tenant,warehouse,base_id,title,rev) c
 WHERE (v.tenant,v.warehouse,v.base_id,v.title,v.rev)=(c.tenant,c.warehouse,c.base_id,c.title,c.rev);
ALTER TABLE kb_version ALTER COLUMN body SET NOT NULL;
ALTER TABLE kb_chunk SET SCHEMA kb_backup_v53;
COMMIT;
