-- Fresh isolated volume only. No credentials or production data.
INSERT INTO sys_tenant VALUES('synthetic','离线验收',TRUE);
INSERT INTO sys_warehouse VALUES('synthetic','A','合成一号仓',TRUE);
INSERT INTO wms_inventory(tenant,warehouse,material_code,total_qty,reserved_qty,frozen_qty)
 VALUES('synthetic','A','SAMPLE',10,0,0);
INSERT INTO wms_health_day(tenant,warehouse,business_day,material_code,outbound_qty,outbound_cost,stock_value,demand_qty)
 WITH RECURSIVE days(n) AS (SELECT 0 UNION ALL SELECT n+1 FROM days WHERE n<29)
 SELECT 'synthetic','A',CURRENT_DATE - INTERVAL n DAY,'SAMPLE',1,10,100,2 FROM days;
INSERT INTO wms_health_lot VALUES('synthetic','A',CURRENT_DATE,'SAMPLE','L1',CURRENT_DATE - INTERVAL 90 DAY,10,10);
INSERT INTO wms_health_release VALUES('synthetic','A',CURRENT_DATE,'lab-v30',1,0);
