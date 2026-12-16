-- Only for the isolated sim37 fixture. Preserve historical releases and never modify on-hand counts.
BEGIN;
DO $$
DECLARE src date;
BEGIN
 SELECT max(business_day) INTO src FROM wms_health_release WHERE tenant='sim37';
 IF src IS NULL OR src>current_date OR
    (SELECT count(*) FROM wms_health_release WHERE tenant='sim37' AND business_day=src)<>2
 THEN RAISE EXCEPTION 'Expected two simulation warehouses'; END IF;
 IF src=current_date THEN RETURN; END IF;
 IF EXISTS (
    SELECT 1 FROM wms_inventory i LEFT JOIN wms_health_lot l
      ON i.tenant=l.tenant AND i.warehouse=l.warehouse AND i.material_code=l.material_code AND l.business_day=src
    WHERE i.tenant='sim37' GROUP BY i.warehouse,i.material_code,i.total_qty
    HAVING sum(l.qty) IS DISTINCT FROM i.total_qty::bigint
 ) THEN RAISE EXCEPTION 'Reconcile changed inventory before refreshing'; END IF;
 INSERT INTO wms_health_day
 SELECT tenant,warehouse,current_date-n,material_code,outbound_qty,outbound_cost,stock_value,demand_qty
 FROM wms_health_day CROSS JOIN generate_series(0,29) n
 WHERE tenant='sim37' AND business_day=src AND current_date-n>src;
 INSERT INTO wms_health_lot SELECT tenant,warehouse,current_date,material_code,lot_no,received_on,qty,unit_cost
 FROM wms_health_lot WHERE tenant='sim37' AND business_day=src;
 INSERT INTO wms_health_order SELECT tenant,warehouse,current_date,material_code,order_no,due_on+(current_date-src),remaining_qty,confirmed
 FROM wms_health_order WHERE tenant='sim37' AND business_day=src;
 INSERT INTO wms_supply_plan SELECT tenant,warehouse,material_code,current_date,daily_qty,safety_qty,lead_days
 FROM wms_supply_plan WHERE tenant='sim37' AND plan_date=src;
 INSERT INTO wms_supply_receipt SELECT tenant,warehouse,material_code,current_date,arrival_day,quantity
 FROM wms_supply_receipt WHERE tenant='sim37' AND plan_date=src;
 INSERT INTO wms_health_release SELECT tenant,warehouse,current_date,batch_id,material_count,order_count
 FROM wms_health_release WHERE tenant='sim37' AND business_day=src;
END $$;
COMMIT;
