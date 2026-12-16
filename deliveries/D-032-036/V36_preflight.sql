-- MySQL 8.0. 只读检查，无需升级表结构。在目标 WMS 库的同一会话内执行。
-- 替换租户、仓库编码。业务日期应与 WMS 服务一致。
SET @tenant = 'YOUR_TENANT';
SET @warehouse = 'YOUR_WAREHOUSE';
SET @asof = CURRENT_DATE;
SET @first_day = @asof - INTERVAL '29' DAY;

-- 1. 应有且仅有一行，两个 expected 数应与对应 actual 数相等。
SELECT r.batch_id,r.business_day,r.material_count AS expected_materials,
 (SELECT COUNT(*) FROM wms_inventory WHERE tenant=@tenant AND warehouse=@warehouse) AS actual_materials,
 r.order_count AS expected_orders,
 (SELECT COUNT(*) FROM wms_health_order WHERE tenant=@tenant AND warehouse=@warehouse AND business_day=@asof) AS actual_orders
FROM wms_health_release r WHERE r.tenant=@tenant AND r.warehouse=@warehouse AND r.business_day=@asof;

-- 2. 仅返回异常物料。检查连续30天、批次数量、可用量。
SELECT i.material_code,i.total_qty,i.reserved_qty,i.frozen_qty,
 COALESCE(d.n,0) AS daily_rows,COALESCE(l.qty,0) AS lot_qty
FROM wms_inventory i
LEFT JOIN (SELECT material_code,COUNT(*) AS n FROM wms_health_day
 WHERE tenant=@tenant AND warehouse=@warehouse AND business_day BETWEEN @first_day AND @asof GROUP BY material_code) d
 ON i.material_code=d.material_code
LEFT JOIN (SELECT material_code,SUM(qty) AS qty FROM wms_health_lot
 WHERE tenant=@tenant AND warehouse=@warehouse AND business_day=@asof GROUP BY material_code) l
 ON i.material_code=l.material_code
WHERE i.tenant=@tenant AND i.warehouse=@warehouse
 AND (COALESCE(d.n,0)<>30 OR COALESCE(l.qty,0)<>i.total_qty OR i.total_qty<i.reserved_qty+i.frozen_qty);

-- 3. 异常订单与批次，应为空。
SELECT 'order' AS source_type,o.material_code,o.order_no AS source_no
FROM wms_health_order o LEFT JOIN wms_inventory i
 ON i.tenant=o.tenant AND i.warehouse=o.warehouse AND i.material_code=o.material_code
WHERE o.tenant=@tenant AND o.warehouse=@warehouse AND o.business_day=@asof
 AND (o.due_on<=@asof OR i.material_code IS NULL)
UNION ALL
SELECT 'lot',l.material_code,l.lot_no FROM wms_health_lot l LEFT JOIN wms_inventory i
 ON i.tenant=l.tenant AND i.warehouse=l.warehouse AND i.material_code=l.material_code
WHERE l.tenant=@tenant AND l.warehouse=@warehouse AND l.business_day=@asof
 AND (l.received_on>@asof OR i.material_code IS NULL);

-- 4. 当日已设置安全库存的物料数，缺少配置时不推断阈值。
SELECT COUNT(*) AS safety_configured FROM wms_supply_plan
 WHERE tenant=@tenant AND warehouse=@warehouse AND plan_date=@asof AND safety_qty IS NOT NULL;
