# V6 多租户仓储工作台

## 边界
参考 std_xwms_develop 的 AuthController.getPermissionInfo、PermissionServiceImpl 和 TenantServiceImpl。角色在租户内定义，用户按仓库分配角色。一个已验签令牌仅激活一个租户、仓库和角色。角色菜单须同时属于租户菜单，停用租户、仓库、用户、角色或菜单即时影响后续请求。多个只读页面共享 inventory:read，移除单个菜单只影响入口。撤销数据读取须移除该角色所有 inventory:read 授权。审批仍需独立身份、签名提案和对应操作权限。

Java 提供业务授权和数据库隔离。Agent 验证原有 HS256 凭证并经 MCP 获取 Java 授权，模型不得设置身份。MCP、Java 仅可部署在受信网络，使用独立强随机服务凭据和加密传输，不能将服务令牌下发浏览器。Java 信任通过认证的 MCP 服务传入的身份，不直接接受浏览器令牌。库存分析文件可配置 WMS_HEALTH_FILE，例如 /data/{tenant}/{warehouse}/health.json，快照内租户与仓库必须匹配。知识索引按租户、仓库和角色分别发布。

## 新库和迁移
1. 在新建 MySQL 8.0.16+ 空库使用 utf8mb4、区分大小写的 utf8mb4_bin 排序规则，执行 wms-service/src/main/resources/db/release/V6_fresh.sql。该文件是完整建表脚本，不在旧库叠加。确认 JDBC 与 SQL 文件均为 UTF-8。
2. 配置真实租户、仓库、用户、角色及关系。用户 ID 对应外部 JWT sub。示例仅适用于隔离测试库。
3. 旧库先备份、停写、核对 V2_preflight.sql 与 V1、V3、V4、V25 字段顺序。仅当整个旧库属于一个已确认租户和仓库时，设置会话变量 @tenant、@warehouse，将 V6_import.sql 中 legacy_wms 替换为源库名后，在新库同一会话逐条执行。若旧提案中有其他范围、存在同名冲突或归属不明，停止导入。不要连续向同一目标导入多个带重叠自增主键的旧库。
4. 核对总行数、按物料库存、冻结量、幂等键及提案状态，任一错误执行 ROLLBACK，确认无误后 COMMIT。先在副本演练，再切换 Java 数据源。切回前需核对切换后的写入。历史单仓快照与知识文档也需按实际归属拆分。
5. 签发方需为 WMS 身份系统。JWT iss=wms、aud=wms-agent，包含 exp、tenant、warehouse、sub、role。生产页面填写有效令牌，切换身份后重新加载授权。演示登录为独立模拟只读账户，不提供真实令牌。

## 示例授权
~~~sql
INSERT INTO sys_tenant VALUES ('T001','演示企业',TRUE);
INSERT INTO sys_warehouse VALUES ('T001','WH001','一号仓',TRUE);
INSERT INTO sys_user VALUES ('T001','demo_user','库存查看员',TRUE);
INSERT INTO sys_role VALUES ('T001','reader','只读',TRUE);
INSERT INTO sys_user_role VALUES ('T001','WH001','demo_user','reader');
INSERT INTO sys_tenant_menu SELECT 'T001',code FROM sys_menu WHERE permission_code IN ('inventory:read','profile:read');
INSERT INTO sys_role_menu SELECT tenant,'reader',menu_code FROM sys_tenant_menu WHERE tenant='T001';
~~~

仅通过受控管理流程维护授权关系。示例未启用冻结和监控权限。工作台不承担身份签发或管理员授权编辑。
