BEGIN;
CREATE TABLE wms_job(
 tenant varchar(64),warehouse varchar(64),id uuid,kind varchar(12) NOT NULL CHECK(kind IN ('IN','OUT','MOVE','COUNT')),
 material varchar(128) NOT NULL,lot varchar(128) NOT NULL,box varchar(64) NOT NULL,slot int NOT NULL CHECK(slot>0),
 dest varchar(64),dest_slot int,qty int NOT NULL CHECK(qty>=0),before_qty int NOT NULL,version int NOT NULL,
 creator varchar(64) NOT NULL,reviewer varchar(64),state varchar(16) NOT NULL DEFAULT 'PENDING',
 created timestamptz NOT NULL DEFAULT now(),decided timestamptz,
 PRIMARY KEY(tenant,warehouse,id),FOREIGN KEY(tenant,warehouse,material) REFERENCES wms_inventory(tenant,warehouse,material_code),
 CHECK(reviewer IS NULL OR creator<>reviewer),CHECK(state IN ('PENDING','DONE','REJECTED')));
CREATE INDEX job_scope ON wms_job(tenant,warehouse,state,created DESC);
CREATE TABLE wms_movement(
 tenant varchar(64),warehouse varchar(64),job uuid,material varchar(128) NOT NULL,
 before_total int NOT NULL,after_total int NOT NULL,before_slot int NOT NULL,after_slot int NOT NULL,
 source_cell varchar(128) NOT NULL,target_cell varchar(128),posted timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(tenant,warehouse,job),FOREIGN KEY(tenant,warehouse,job) REFERENCES wms_job);
CREATE INDEX movement_scope ON wms_movement(tenant,warehouse,material,posted DESC);
CREATE TABLE wms_followup(
 tenant varchar(64),warehouse varchar(64),id uuid,material varchar(128) NOT NULL,
 owner_id varchar(64) NOT NULL,decision varchar(500) NOT NULL,due date NOT NULL,
 baseline int NOT NULL,created timestamptz NOT NULL DEFAULT now(),outcome varchar(500),actual int,closed timestamptz,
 PRIMARY KEY(tenant,warehouse,id), FOREIGN KEY(tenant,warehouse,material) REFERENCES wms_inventory(tenant,warehouse,material_code));
CREATE INDEX follow_scope ON wms_followup(tenant,warehouse,owner_id,due);
GRANT SELECT,INSERT,UPDATE ON wms_job,wms_followup TO wms_java;
GRANT SELECT,INSERT ON wms_movement TO wms_java;
GRANT INSERT,UPDATE,DELETE ON wms_box_slot TO wms_java;
INSERT INTO sys_menu(code,section_name,label,permission_code,sort_order) VALUES
 ('ledger','仓储运营','库存台账与复盘','inventory:read',51),
 ('posting','仓储运营','作业申请','posting:request',52),
 ('verify','审批中心','作业复核','posting:approve',53);
INSERT INTO sys_tenant_menu SELECT t.id,m.code FROM sys_tenant t CROSS JOIN sys_menu m WHERE m.code IN ('ledger','posting','verify');
INSERT INTO sys_role_menu SELECT DISTINCT r.tenant,r.role_id,'ledger' FROM sys_role_menu r JOIN sys_menu m ON m.code=r.menu_code WHERE m.permission_code='inventory:read';
-- Only provision new write permissions for the simulation tenant.
INSERT INTO sys_role_menu VALUES ('sim37','platform','posting'),('sim37','reviewer','verify');
COMMIT;
