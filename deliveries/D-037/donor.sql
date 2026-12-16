-- Simulated slow-moving stock in WH002. Keep 34 units as safety stock.
BEGIN;
UPDATE wms_health_day SET outbound_qty=0,outbound_cost=0,demand_qty=0
 WHERE tenant='sim37' AND warehouse='WH002' AND material_code='MAT002'
 AND business_day BETWEEN current_date-29 AND current_date;
UPDATE wms_supply_plan SET daily_qty=0,safety_qty=34
 WHERE tenant='sim37' AND warehouse='WH002' AND material_code='MAT002' AND plan_date=current_date;
UPDATE wms_health_lot SET received_on=current_date-120
 WHERE tenant='sim37' AND warehouse='WH002' AND material_code='MAT002' AND business_day=current_date;
COMMIT;
