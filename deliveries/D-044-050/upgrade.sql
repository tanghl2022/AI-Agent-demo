BEGIN;
CREATE TABLE wms_order_detail(
 tenant varchar(64), warehouse varchar(64), kind varchar(16), order_no varchar(64), material varchar(64),
 lot varchar(128),step varchar(60), blocker varchar(400), observed_at timestamptz DEFAULT now(),
 count_started timestamptz,count_finished timestamptz,cell varchar(128),
 PRIMARY KEY(tenant,warehouse,kind,order_no,material),
 FOREIGN KEY(tenant,warehouse,kind,order_no,material) REFERENCES wms_activity,
 CHECK(count_finished IS NULL OR count_finished>=count_started));
CREATE TABLE wms_reservation(
 tenant varchar(64),warehouse varchar(64),kind varchar(16) NOT NULL DEFAULT 'outbound' CHECK(kind='outbound'),
 order_no varchar(64),material varchar(64),qty int NOT NULL CHECK(qty>0),created timestamptz NOT NULL DEFAULT now(),
 released timestamptz,PRIMARY KEY(tenant,warehouse,order_no,material),
 FOREIGN KEY(tenant,warehouse,kind,order_no,material) REFERENCES wms_activity,
 CHECK(released IS NULL OR released>=created));
CREATE INDEX reservation_material ON wms_reservation(tenant,warehouse,material) WHERE released IS NULL;
CREATE TABLE wms_lot_event(
 tenant varchar(64),warehouse varchar(64),event_id varchar(96),material varchar(128) NOT NULL,
 lot varchar(128) NOT NULL,occurred timestamptz NOT NULL,kind varchar(12) NOT NULL CHECK(kind IN ('IN','OUT','MOVE')),
 order_no varchar(96) NOT NULL,source_cell varchar(128),target_cell varchar(128),qty int NOT NULL CHECK(qty>0),
 PRIMARY KEY(tenant,warehouse,event_id),
 CHECK((kind='IN' OR source_cell IS NOT NULL) AND (kind='OUT' OR target_cell IS NOT NULL)));
CREATE INDEX lot_timeline ON wms_lot_event(tenant,warehouse,material,lot,occurred);
CREATE INDEX docs_work ON wms_activity(tenant,warehouse,kind,business_day DESC,order_no);
CREATE INDEX docs_job ON wms_job(tenant,warehouse,kind,material,created DESC);
CREATE INDEX docs_transfer ON wms_transfer_request(tenant,warehouse,business_day DESC);
CREATE INDEX docs_lots ON wms_health_lot(tenant,warehouse,material_code,lot_no,business_day DESC);
GRANT SELECT ON wms_order_detail,wms_reservation,wms_lot_event TO wms_java;
INSERT INTO sys_menu(code,section_name,label,permission_code,sort_order) VALUES
 ('receipts','单据查询','入库订单','inventory:read',101),
 ('shipments','单据查询','出库订单','inventory:read',102),
 ('holds','单据查询','库存预占','inventory:read',103),
 ('batches','单据查询','批次追溯','inventory:read',104),
 ('transferlog','单据查询','调拨单','inventory:read',105),
 ('counts','单据查询','盘点差异','inventory:read',106);
INSERT INTO sys_tenant_menu SELECT t.id,m.code FROM sys_tenant t CROSS JOIN sys_menu m WHERE m.section_name='单据查询';
INSERT INTO sys_role_menu SELECT DISTINCT r.tenant,r.role_id,m.code FROM sys_role_menu r JOIN sys_menu p ON p.code=r.menu_code
 CROSS JOIN sys_menu m WHERE m.section_name='单据查询' AND p.permission_code='inventory:read';
COMMIT;
