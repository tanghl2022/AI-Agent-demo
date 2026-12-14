# WMS Agent 1.0 至 4.0 迭代手册

本轮按四个可运行增量实施，版本号表示交付里程碑。每版目录包含 behaviors、decisions、contracts、tasks 和 verification。G1 为本轮自主计划的设计检查，G2 为隔离环境检查，均不代表人工生产审批。未创建 Git 标签或独立发布包。

|里程碑|设计和案例|数据与接口|
|---|---|---|
|[1.0](v1.0/verification.md)|[真实库存与库位](v1.0/tasks.md)|V1.sql 建主库存、操作幂等记录、库位分布。替换库存及库位固定值。|
|[2.0](v2.0/verification.md)|[物料证据隔离](v2.0/tasks.md)|V2_preflight.sql 只读检查。主图把合并后的目标传入分析循环，执行前及结果事件发布前核对。|
|[3.0](v3.0/verification.md)|[制度查询](v3.0/tasks.md)|V3.sql 建制度版本表。/sop F → wms_sop → Java SOP。|
|[4.0](v4.0/verification.md)|[补货分析](v4.0/tasks.md)|V4.sql 建计划和在途表。/replenish MAT001 → wms_replenishment → Java ReplenishmentService。|

## 部署边界

* Java 项目在同级 wms-service。SQL 位于 src/main/resources/db/release。MySQL 8.0.16+ 空测试库由 DBA 依次执行 V1、V2_preflight、V3、V4。已存在表先用 SHOW CREATE TABLE 比较列、唯一键、约束和字符集，CREATE IF NOT EXISTS 不会升级旧结构。V2 两个结果集都应为空，异常应在 WMS 核实。生产迁移前备份，优先在副本演练。回退应用时停用新增入口并保留新表，不删除业务数据。
* 单个 Java 实例只服务一个租户的一个仓库，旧库存表仅按 material_code 唯一。禁止在混仓数据库直接使用。由受控业务同步维护已发布 SOP、当日计划和当日未入账的确认在途快照。计划和在途需原子发布，日期按数据库业务时区。缺少当日计划拒绝查询，当日计划存在且无在途行代表已确认在途为零。
* 七日建议量为 max(0, 7 × 日耗 + 安全库存 − 可用库存 − 七日内确认在途)。需求不能重复包含已预占的出库。峰值缺口从首日到交期日逐日先消耗、再入账，记录到货前最大负余额的绝对值。它不包含安全库存。两个指标不能简单相加。无采购订单生成、审批、调拨或自动写入。
* 启动 Java 时设置 WMS_ADVICE_TOKEN，与 MCP 的 WMS_SERVICE_TOKEN 同值。MCP 与 Agent 使用另一枚共享 MCP_ACCESS_TOKEN。凭据由密钥服务注入。MCP 还需 WMS_SERVICE_BASE_URL；Agent 配置 INVENTORY_TOOL_SOURCE=mcp、MCP_SERVER_URL、ADVICE_TENANT_ID、ADVICE_WAREHOUSE_ID 和原有模型、Checkpoint、审计配置。两个新增工具仅在 MCP 配齐两枚令牌时注册。两种服务凭据不代表终端用户身份，现有库存接口另需部署在可信网络及鉴权网关之后。
* 原有聊天和流式接口支持独立单轮命令，不写入待审批工作流。只允许公开给该实例所有用户的制度。补货命令需要可信认证中间件在 request.state.request_context 写入与当前会话对应的 RequestContext，租户和仓库须与实例一致。当前仓库没有自带企业 SSO；未接入时补货会拒绝，不能从聊天文字或任意客户端身份头补充。新增命令不经过 LLM。
* 显式命令使用 1–64 位英文字母、数字、下划线和连字符。3.0 为按主题精确查询，4.0 为供需测算。语义检索、模型评测基线、全链路租户权限、采购平台选商与审批仍在后续范围。

## 复跑

在 Agent 根目录执行 `.venv\Scripts\python.exe -m pytest -q`。完整测试包含架构依赖、意图结构化输入、上下文、Agent 模拟决策、错误物料、无证据 999、MCP 协议、审批回归。结果不能用于宣称模型准确率。

Java 17 和 Maven 环境可在 wms-service 的干净副本执行 `mvn -Dtest=ReleaseTest test`。本次使用本地缓存依赖直接 javac -parameters 编译并执行 ReleaseTest.main，未执行 Maven 生命周期。ReleaseTest 使用独立 Spring 配置名和内存 H2，不加载业务 application.yaml。可在 IDE 以测试类路径运行 org.example.ReleaseProvider，获取 PROVIDER_PORT 输出。在 90 秒内从 Agent 根目录运行：

```powershell
$env:RELEASE_PROVIDER_PORT = '替换为实际端口'
.\.venv\Scripts\python.exe -m pytest backend/tests/release_provider_check.py -q
```

临时服务仅绑定 127.0.0.1，数据随进程退出销毁。样例令牌只适用于本机测试。未执行真实 MySQL 写入、真实模型调用和生产部署。

## 后续增量 · 本机联合验收

独立入口 http://127.0.0.1:8010/ 在本机单用户环境使用，任何能访问本机回环的本地用户都可获得只读演示会话。仅使用模拟业务数据。页面由 8010 直接提供，禁止跨源请求，不复用 5173 会话。模型会收到演示问题和模拟数据，可能产生 API 费用。不要输入真实敏感信息。原应用认证和真实数据库不变。

从工作区根目录运行 scripts/start-lab.ps1。需要本地 Java 17、当前机器上的 Maven 缓存与 H2、已安装依赖的 frontend 和项目虚拟环境。可用 -Jdk、-Repository、-H2 覆盖路径。独立 Spring 测试实例仅运行约四小时，内存会话与 H2 数据随进程退出清除。正常启动入口仍为 wms_agent.run，不启用实验身份。

运行 .venv/Scripts/python.exe backend/tests/check_lab_http.py 验证库存、SOP、补货、制度联合复核、库存异常分析。接口走 HTTP SSE，模型和 MCP、Spring、H2 为实际运行实例。没有操作浏览器或写入业务库。验证时以等价的手工启动命令启动，打包的 PowerShell 脚本做了语法检查。

本轮最终全量 pytest 149 通过，其中独立套件 91 通过，Vue 5 通过且构建成功，Java ReleaseTest 通过，HTTP 用例 5 通过。真实意图评测在最终渲染调整前完成，规则 6/6、模型 8/8，字段样本 55/55。调整后再验真实模型库存分析与全套离线测试。
