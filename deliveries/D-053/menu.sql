BEGIN;
INSERT INTO sys_menu(code,section_name,label,permission_code,sort_order)
SELECT x.code,m.section_name,x.label,m.permission_code,m.sort_order+1 FROM sys_menu m JOIN
(VALUES ('documents','strategies','切片策略管理'),('chunks','comparison','切片效果对比')) x(parent,code,label) ON m.code=x.parent;
INSERT INTO sys_tenant_menu SELECT tenant,CASE menu_code WHEN 'documents' THEN 'strategies' ELSE 'comparison' END
 FROM sys_tenant_menu WHERE menu_code IN ('documents','chunks');
INSERT INTO sys_role_menu SELECT tenant,role_id,CASE menu_code WHEN 'documents' THEN 'strategies' ELSE 'comparison' END
 FROM sys_role_menu WHERE menu_code IN ('documents','chunks');
COMMIT;
