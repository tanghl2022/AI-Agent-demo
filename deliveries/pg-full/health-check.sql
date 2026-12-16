-- PostgreSQL 16. Edit tenant and warehouse below before checking a different scope.
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL wms.tenant = 'default';
SET LOCAL wms.warehouse = 'WH001';
SELECT current_database(), current_date, count(*) AS inventory_rows FROM wms_inventory
 WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse');

-- 1. 应有且仅有一行，两个 expected 数应与对应 actual 数相等。
SELECT r.batch_id,r.business_day,r.material_count AS expected_materials,
 (SELECT COUNT(*) FROM wms_inventory WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse')) AS actual_materials,
 r.order_count AS expected_orders,
 (SELECT COUNT(*) FROM wms_health_order WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse') AND business_day=CURRENT_DATE) AS actual_orders
FROM wms_health_release r WHERE r.tenant=current_setting('wms.tenant') AND r.warehouse=current_setting('wms.warehouse') AND r.business_day=CURRENT_DATE;

-- 2. 仅返回异常物料。检查连续30天、批次数量、可用量。
SELECT i.material_code,i.total_qty,i.reserved_qty,i.frozen_qty,
 COALESCE(d.n,0) AS daily_rows,COALESCE(l.qty,0) AS lot_qty
FROM wms_inventory i
LEFT JOIN (SELECT material_code,COUNT(*) AS n FROM wms_health_day
 WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse') AND business_day BETWEEN (CURRENT_DATE - 29) AND CURRENT_DATE GROUP BY material_code) d
 ON i.material_code=d.material_code
LEFT JOIN (SELECT material_code,SUM(qty) AS qty FROM wms_health_lot
 WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse') AND business_day=CURRENT_DATE GROUP BY material_code) l
 ON i.material_code=l.material_code
WHERE i.tenant=current_setting('wms.tenant') AND i.warehouse=current_setting('wms.warehouse')
 AND (COALESCE(d.n,0)<>30 OR COALESCE(l.qty,0)<>i.total_qty OR i.total_qty<i.reserved_qty+i.frozen_qty);

-- 3. 异常订单与批次，应为空。
SELECT 'order' AS source_type,o.material_code,o.order_no AS source_no
FROM wms_health_order o LEFT JOIN wms_inventory i
 ON i.tenant=o.tenant AND i.warehouse=o.warehouse AND i.material_code=o.material_code
WHERE o.tenant=current_setting('wms.tenant') AND o.warehouse=current_setting('wms.warehouse') AND o.business_day=CURRENT_DATE
 AND (o.due_on<=CURRENT_DATE OR i.material_code IS NULL)
UNION ALL
SELECT 'lot',l.material_code,l.lot_no FROM wms_health_lot l LEFT JOIN wms_inventory i
 ON i.tenant=l.tenant AND i.warehouse=l.warehouse AND i.material_code=l.material_code
WHERE l.tenant=current_setting('wms.tenant') AND l.warehouse=current_setting('wms.warehouse') AND l.business_day=CURRENT_DATE
 AND (l.received_on>CURRENT_DATE OR i.material_code IS NULL);

-- 4. 当日已设置安全库存的物料数，缺少配置时不推断阈值。
SELECT COUNT(*) AS safety_configured FROM wms_supply_plan
 WHERE tenant=current_setting('wms.tenant') AND warehouse=current_setting('wms.warehouse') AND plan_date=CURRENT_DATE AND safety_qty IS NOT NULL;
COMMIT;
