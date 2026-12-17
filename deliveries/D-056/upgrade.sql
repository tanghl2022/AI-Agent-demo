BEGIN;
CREATE TEMP TABLE nav56(code text PRIMARY KEY,section_name text,label text,sort_order integer,source text) ON COMMIT DROP;
INSERT INTO nav56 VALUES
('simulation','智能决策','方案模拟',379,'report'),
('faq','AI 智能助手','常用问题',434,'chat'),
('bases','知识中心','知识库管理',490,NULL),
('documents','知识中心','文档管理',492,NULL),
('chunks','知识中心','知识切片管理',494,NULL),
('vectors','知识中心','向量化任务',496,'retrieval'),
('knowledge','知识中心','制度中心',498,NULL),
('retrieval','知识中心','检索测试',500,NULL),
('evaluation','知识中心','检索效果评测',502,'aistatus'),
('versions','知识中心','知识版本管理',504,NULL),
('usage','知识中心','知识使用统计',506,NULL),
('strategies','知识中心','切片策略管理',508,NULL),
('comparison','知识中心','切片效果对比',510,NULL),
('users','系统管理','用户管理',610,NULL),
('roles','系统管理','角色管理',612,NULL),
('permissions','系统管理','权限管理',614,'roles'),
('aistatus','系统管理','模型配置',616,NULL),
('monitor','系统管理','Agent运行监控',618,NULL),
('operations','系统管理','操作审计',620,NULL),
('parameters','系统管理','系统参数',622,'aistatus'),
('tenants','系统管理','租户管理',624,NULL),
('menus','系统管理','菜单管理',626,NULL),
('dictionary','系统管理','数据字典',628,NULL),
('logins','系统管理','登录日志',630,NULL),
('access','系统管理','我的权限',632,NULL);
UPDATE sys_menu m SET section_name=l.section_name,label=l.label,sort_order=l.sort_order
 FROM nav56 l WHERE m.code=l.code AND l.source IS NULL;
CREATE TEMP TABLE new56 ON COMMIT DROP AS
WITH added AS (
 INSERT INTO sys_menu(code,section_name,label,permission_code,sort_order,enabled)
 SELECT n.code,n.section_name,n.label,m.permission_code,n.sort_order,m.enabled
 FROM nav56 n JOIN sys_menu m ON m.code=n.source
 ON CONFLICT(code) DO NOTHING RETURNING code
) SELECT n.code,n.source FROM added JOIN nav56 n USING(code);
INSERT INTO sys_tenant_menu(tenant,menu_code)
 SELECT t.tenant,n.code FROM sys_tenant_menu t JOIN new56 n ON n.source=t.menu_code;
INSERT INTO sys_role_menu(tenant,role_id,menu_code)
 SELECT r.tenant,r.role_id,n.code FROM sys_role_menu r JOIN new56 n ON n.source=r.menu_code;
DO $$ BEGIN
 IF EXISTS(SELECT FROM nav56 n LEFT JOIN sys_menu m USING(code) LEFT JOIN sys_menu s ON s.code=n.source
 WHERE m.code IS NULL OR (n.source IS NOT NULL AND m.permission_code IS DISTINCT FROM s.permission_code))
 THEN RAISE EXCEPTION 'Unexpected menu registry'; END IF;
END $$;
COMMIT;
