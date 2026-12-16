BEGIN;
ALTER TABLE wms_order_detail ADD COLUMN revision integer NOT NULL DEFAULT 0,
 ADD COLUMN cancelled_at timestamptz, ADD COLUMN owner_id varchar(64);
ALTER TABLE wms_job ADD COLUMN order_no varchar(64), ADD COLUMN posting_note varchar(400),
 ADD COLUMN transfer_id bigint REFERENCES wms_transfer_request(id);
CREATE UNIQUE INDEX job_transfer_once ON wms_job(tenant,warehouse,transfer_id) WHERE transfer_id IS NOT NULL;
CREATE UNIQUE INDEX job_pending_line ON wms_job(tenant,warehouse,kind,order_no,material)
 WHERE state='PENDING' AND order_no IS NOT NULL;
CREATE TABLE wms_line_history(
 tenant varchar(64),warehouse varchar(64),kind varchar(16),order_no varchar(64),material varchar(64),
 revision int,action varchar(20) NOT NULL,qty int NOT NULL,actor varchar(64) NOT NULL,
 happened timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(tenant,warehouse,kind,order_no,material,revision),
 FOREIGN KEY(tenant,warehouse,kind,order_no,material) REFERENCES wms_order_detail);
CREATE INDEX open_order_material ON wms_activity(tenant,warehouse,material,business_day DESC) WHERE completed_day IS NULL;
ALTER TABLE wms_transfer_order ADD COLUMN executed_by varchar(64), ADD COLUMN executed_at timestamptz;
GRANT INSERT,UPDATE ON wms_order_detail,wms_reservation TO wms_java;
GRANT SELECT,INSERT ON wms_line_history TO wms_java;
UPDATE sys_menu SET label=CASE code WHEN 'posting' THEN '库存作业' WHEN 'verify' THEN '作业记录'
 WHEN 'reviews' THEN '调拨记录' WHEN 'transfers' THEN '调拨执行' END
 WHERE code IN ('posting','verify','reviews','transfers');
COMMIT;
