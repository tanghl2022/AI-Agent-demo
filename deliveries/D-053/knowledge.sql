BEGIN;
CREATE TABLE kb_strategy(
 tenant varchar(64),warehouse varchar(64),base_id varchar(64),name varchar(64),config text NOT NULL,
 PRIMARY KEY(tenant,warehouse,base_id,name),FOREIGN KEY(tenant,warehouse,base_id) REFERENCES kb_base);
CREATE TABLE kb_source(
 tenant varchar(64),warehouse varchar(64),base_id varchar(64),title varchar(100),rev integer,
 config text NOT NULL, pages text NOT NULL,
 PRIMARY KEY(tenant,warehouse,base_id,title,rev),FOREIGN KEY(tenant,warehouse,base_id,title,rev) REFERENCES kb_version);
GRANT SELECT,INSERT,UPDATE ON kb_strategy TO wms_kb_app;
GRANT SELECT,INSERT ON kb_source TO wms_kb_app;
COMMIT;
