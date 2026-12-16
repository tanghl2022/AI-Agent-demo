-- Only the isolated sim37 tenant. No changes to balances, holds or approvals in any other tenant.
BEGIN;
INSERT INTO wms_activity(tenant,warehouse,kind,order_no,material,business_day,due_day,completed_day,expected,actual)
SELECT 'sim37','WH001',kind,doc,sku,current_date+offset_day,current_date+offset_day,
 CASE WHEN completed THEN current_date+offset_day END,expected,actual FROM (VALUES
 ('inbound','IN-4401','MAT002',0,false,60,20),
 ('inbound','IN-4402','MAT004',0,false,40,0),
 ('inbound','IN-4403','MAT002',-32,true,100,100),
 ('outbound','OUT-4501','MAT002',0,false,50,0),
 ('outbound','OUT-4502','MAT002',0,false,30,0),
 ('outbound','OUT-4503','MAT002',0,false,18,0),
 ('outbound','OUT-4504','MAT004',0,false,25,5),
 ('counting','CK-4901','MAT002',0,true,100,96),
 ('counting','CK-4902','MAT003',0,true,240,241)
) v(kind,doc,sku,offset_day,completed,expected,actual);
INSERT INTO wms_reservation(tenant,warehouse,order_no,material,qty) VALUES
 ('sim37','WH001','OUT-4501','MAT002',50),('sim37','WH001','OUT-4502','MAT002',30);
INSERT INTO wms_order_detail(tenant,warehouse,kind,order_no,material,step,blocker,lot)
VALUES ('sim37','WH001','inbound','IN-4401','MAT002','收货复核','到货数量与送货单不符，等待供应商确认',NULL),
 ('sim37','WH001','inbound','IN-4402','MAT004','待质检','尚未收到质检放行记录',NULL),
 ('sim37','WH001','inbound','IN-4403','MAT002','已上架',NULL,'B-MAT002');
INSERT INTO wms_order_detail(tenant,warehouse,kind,order_no,material,count_started,count_finished,cell)
VALUES ('sim37','WH001','counting','CK-4901','MAT002',now()-interval '2 hours',now()-interval '10 minutes','A-002'),
 ('sim37','WH001','counting','CK-4902','MAT003',now()-interval '2 hours',now()-interval '10 minutes','A-003');
INSERT INTO wms_lot_event VALUES
 ('sim37','WH001','E1','MAT002','B-MAT002',current_date-32,'IN','IN-4403',NULL,'STAGE-01',100),
 ('sim37','WH001','E2','MAT002','B-MAT002',current_date-31,'MOVE','MV-4701','STAGE-01','A-002',100),
 ('sim37','WH001','E3','MAT002','B-MAT002',now()-interval '65 minutes','OUT','OUT-4901','A-002',NULL,4),
 ('sim37','WH001','E4','MAT002','B-MAT002',now()-interval '4 minutes','IN','IN-4901',NULL,'A-002',4);
INSERT INTO wms_transfer_request(tenant,warehouse,source_id,material,qty,requester,status,business_day,request_key)
 VALUES ('sim37','WH001','WH002','MAT004',1,'admin','PENDING',current_date,'demo-4801');
COMMIT;
