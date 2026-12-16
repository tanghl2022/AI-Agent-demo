SELECT datname, has_database_privilege('wms_java',datname,'CONNECT') AS java_connect,
 has_database_privilege('wms_agent_app',datname,'CONNECT') AS agent_connect,
 has_database_privilege('wms_kb_app',datname,'CONNECT') AS kb_connect
FROM pg_database WHERE datname IN ('std_wms_ai','wms_agent','wms_knowledge');
SET ROLE wms_java;
SELECT current_database(), (SELECT count(*) FROM sys_menu) menus,
 (SELECT count(*) FROM sys_role) roles, (SELECT count(*) FROM wms_inventory) inventory,
 has_table_privilege('wms_agent_app','wms_inventory','SELECT') agent_inventory_read,
 has_table_privilege('wms_kb_app','wms_inventory','SELECT') kb_inventory_read;
RESET ROLE;
