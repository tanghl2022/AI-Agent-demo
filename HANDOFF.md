# WMS AI Agent 新窗口交接（V114）

先读 AGENTS.md、architecture/BASELINE.md、[V114 交付](deliveries/D-114/README.md) 和 [源码导航](backend/wms_agent/README.md)。设备与运营联合诊断已启用，VCS 仍为可选演练，禁止现场归因。从 V104.1 升级只需更新 Agent 与前端，无新 SQL。更早版本升级前在 wms_knowledge 执行 deliveries/D-104/upgrade.sql，再更新 Java 314f0dd、WMS MCP、Agent 和前端。仅新上传且未被编辑的发布版本支持下载原件。混合问答复用复合图，订单与制度分别核验，不能从人工审批推断主管审批。知识检索阶段在执行面板，证据预览在回答上方。模型配置页查看 MCP 能力目录，新增工具默认未审批，动态规划先接入库存记录。库存与库位目标分开核验。支持口语多目标选择、条件补查与物料补码。模型根据授权证据选择停止或核对今日未完成入库或出库，首查有新增证据时可复核另一方向，每个方向最多一次。

## V63 交接存档

V63 按职责整理 Agent 源码。先读 AGENTS.md 第 11 节、architecture/BASELINE.md、[源码导航](backend/wms_agent/README.md) 和 [交付说明](deliveries/D-063/README.md)。对外接口、启动命令和数据库不变。早期交接记录的文件路径以新导航为准。

## V62 交接存档

V62 运行监控见 [交付说明](deliveries/D-062/README.md)。在 wms_agent 运行库执行升级脚本并重启 Agent 后可查历史，保留 monitor:read 和当前仓隔离。未迁移时支持内存降级。Java 和 MCP Server 无需变更。

## V61 交接存档

2026-12-17 · 使用简体中文。先读 AGENTS.md、architecture/BASELINE.md 及 deliveries/D-061/README.md。Java 仍为 8f385b3。V61 复合只读子图入口为 backend/wms_agent/apps/warehouse/agent/planning.py，模型用量在当前仓运行监控中查看，需要 monitor:read。未部署、未重启，无数据库迁移。VCS 演练默认关闭，不能用于现场归因。

## V60 交接存档

2026-12-17 · 使用简体中文。先读 AGENTS.md、architecture/BASELINE.md、ADR-006 和 deliveries/D-060/README.md。Java 8f385b3 在 wms-service 下新增独立 vcs-simulator 模块。VCS 演练默认关闭。运行 backend/.venv/Scripts/python.exe scripts/vcs-demo.py 可单独问答，无需真实设备或 WMS 数据。完整网页环境启动方式见交付说明。没有重启原有服务。不要将演练信息作为正式业务数据。

## V59 交接存档

2026-12-17 · 使用简体中文。先读 AGENTS.md、architecture/BASELINE.md 和 deliveries/D-059/README.md。沿用 V58 架构，新增 wms_inventory_records。Java 对应 633f579。没有重启、部署或修改数据库，验证运行环境时请先确认实际 Java 包、MCP 和 Agent 版本。

MCP 工具定义在 mcp-server/wms_mcp/tools/records.py，HTTP 适配在 clients/records.py，注册在 server.py。当前仓真实登录会话按有效菜单查料箱、批次、流水、冻结申请，聊天按明确物料和页码读取。不要把冻结申请当作实际冻结余额。

## V58 交接存档

2026-12-17 · 使用简体中文。先读 AGENTS.md、architecture/BASELINE.md 和 deliveries/D-058/README.md。V58 已完成首批意图路由整合。没有部署、重启、迁移、向量回填或实际库存过账。以下 V57 记录保留为历史环境参考，端口、快照和部署版本请按需重新核实。

入口 AgentService.chat → rule_intent / 专业分流 → LangGraph。今日概览、模糊单据与知识分类复用主图结构化识别。read_intent.py 通过 Runtime 接收本次授权读取能力。现有经营分析、明确单据、知识问答和复合调查仍保留专用分流。尚未实现通用自主规划。

## V57 交接存档

### V57 接手顺序

1. 阅读 [工程规则](AGENTS.md)、[架构基线](architecture/BASELINE.md) 和 [V57 交付记录](deliveries/D-057/architecture.md)。[Word 评审版](architecture/WMS-Architecture.docx) 与基线正文一致。
2. 两个仓库分别检查 `git status --short --branch` 和 `git log -3 --oneline`。共同分支为 `codex/inventory-analysis`。下表列的是本次交接文档提交前的状态。
3. 开发前阅读相关 ADR 和对应迭代的 behaviors.md、decisions.md、contracts.md、tasks.md。复用现有页面、工具和 Java 规则。功能改动按影响范围同步前后端、验证性能、提供适用的数据库脚本、提交并推送。仅问答时无需修改项目。

| 仓库 | 本机路径 | 已推送的版本与注意事项 |
| --- | --- | --- |
| Agent、MCP、前端 | `D:\IDEA\AI\wms-agent-demo` | V57 功能 `536ebad`，架构基线 `3bc5f5a`。交接前工作区干净。 |
| Java WMS | `D:\IDEA\AI\wms-service` | `9a21da4`。工作区原有 `src/test/resources/db/demo_inventory.sql` 修改标记，未纳入本轮提交，不要覆盖或顺带提交。 |

参考项目为 `E:\IDEA\SZJH\treasury-brain` 和 `D:\IDEA\std_xwms_develop`。旧记录中的 D:\AI 路径、MySQL 主库和早期演示启动方式不适用于当前部署。

## 运行与权限边界

- 11:37 核对本机端口均在监听。前端 http://127.0.0.1:5173，Agent 8000，MCP 8001，Java 8080，PostgreSQL 5432，Ollama 11434。监听状态只代表检查时点。按需使用 PowerShell 7.4 和 [启动脚本](scripts/start-postgres.ps1)，默认 Java 包位于 deliveries/pg-full/local，修改源码后须核对实际部署的包。
- 人工业务操作从前端经 Java 确认、授权和事务处理。聊天助手仅分析与模拟，不发起审批、不执行库存变更。业务和知识访问走 Agent → MCP → Java，Java 连接 std_wms_ai 和 wms_knowledge。Agent 仅为检查点、技术审计访问 wms_agent。
- 模型配置在本机 backend/.env，勿输出或提交密钥。当前 pgvector 启用，线上 text-embedding-v4，1024 维。切换 local 后使用 Ollama 的 qwen3-embedding:4b。新资料外发需核对授权，过去的 14 片授权仅限当次，草稿与归档不得线上回填。精排尚未启用。
- sim37 / WH001 为已有演练数据范围，勿将其作为生产数据。sim37/admin 默认没有 monitor:read。本机可选执行 [监控授权脚本](deliveries/D-061/grant-sim37-monitor.sql)，授权范围为 sim37 下所有 platform 成员，重新登录后生效。不得用虚拟记录填补正式业务数据。

## 已交付和待核实

| 主题 | 当前状态 | 后续核查入口 |
| --- | --- | --- |
| 全仓概览 | “帮我分析一下今天仓库的运行情况，看看有没有需要我重点关注的问题。”已通过真实接口，单次 242 ms。今日业务和历史未结风险分开，不再追问物料。 | backend/wms_agent/apps/warehouse/agent/daily.py、service.py |
| 入库办理 | 有库存作业权限时，入库订单的未完成行可点“办理入库”。读取订单和台账，支持分次收货。已验证单号 10001 的读取，未实际过账，尚未做浏览器点击验收。 | frontend/src/components/DocumentBrowser.vue、Workbench.vue，Java 的 WorkbenchService、OrderLines |
| 分析与决策 | 支持预占追问、跨单据调查、超期预占释放模拟。部分请求先由 Python 分流，其余进入 LangGraph。统一自主规划、多 Agent 协作和长期记忆仍属待确认方向。 | [V56 说明](deliveries/D-056/README.md)、order_inquiry.py |
| 知识问答 | 已有切片分行存储、BM25、pgvector、HNSW、RRF 和引用。向量回填入口在知识中心的“向量化任务”，当前由页面手动发起。 | [配置说明](deliveries/D-055/README.md)、backend/wms_agent/semantic.py、rag.py |

**优先关注健康快照。** 交接时只读核实 sim37 的 WH001、WH002 最新 wms_health_release 均为 2026-12-16。12 月 17 日七天预测缺少当日有效快照。若用户要求修复，先查 Java HealthData、InventoryHealth 与上游日结来源，核对连续 30 天明细、批次、在途和总账。不要改日期冒充新快照。实时单据查询和预占模拟可独立使用。

V57 上次验证通过后端 248 项、Agent 评测 151 项、前端 37 项及生产构建。V57 无新增数据库迁移。新窗口如有改动，请重新验证，不能沿用旧成绩作为本轮结果。

## 以下为各版本历史记录

下文仅供追溯。若与当前基线冲突，以最新用户指示、已确认的架构决策和核验后的运行状态为准。

# V56 本机交接 · 2026-12-17

[菜单调整、预占调查与测算](deliveries/D-056/README.md) 已部署。Java 9a21da4。重新登录后按权限显示菜单。向量回填移至知识中心的向量化任务。库存健康需当日快照，实时模拟不依赖日结。

# 语义检索升级 · 2026-12-17

[配置和回填说明](deliveries/D-055/README.md)。沿用 V54 分行结构，Java 424b34b。backend/.env 使用 WMS_EMBEDDING_PROVIDER 切换 local 和 online，重启 Agent 生效。已发布启用的 14 片已分别生成 Ollama 和 text-embedding-v4 向量。线上只手动回填已发布启用切片，草稿和归档不发送。精排未启用。

# V54 本机交接 · 2026-12-17

[分行存储及查询](deliveries/D-054/README.md) 已部署，Java 3cf9c1c。kb_version.body 已移除，历史文档中的旧 SQL 不再适用。

# V53 本机交接 · 2026-12-17

[切片策略与版本对比](deliveries/D-053/README.md) 已部署，Java 2da876b。新版本保留解析文本，旧草稿未修改。重新登录刷新菜单。

# V52 本机交接 · 2026-12-16

[菜单与订单入口](deliveries/D-052/README.md) 已升级，配套 Java 2c4fe0d。重新登录刷新菜单。入库及出库订单页允许有库存作业权限的用户直接新增。

# V51 本机交接 · 2026-12-16

[收发、预占、调拨与盘点](deliveries/D-051/README.md) 已升级。Java 885707c。以上作业由操作人直接确认，无第二人复核，原记录菜单只读。Agent 和 MCP 不执行库存写入。冻结审批保持原规则。下文为旧版记录。

# V50 本机交接 · 2026-12-16

已执行 [单据查询升级](deliveries/D-044-050/README.md)，配套 Java ac6fc8e。Agent 和 MCP 只读，人工操作从前端直达 Java。请重新登录刷新菜单。下文为历史记录。

# V43 本机交接 · 2026-12-16

当前使用 PostgreSQL 16 三库。入口见 [V38–43 手册](deliveries/D-038-043/README.md)、[测试记录](deliveries/D-038-043/tasks.md) 和 [V37](deliveries/D-037/README.md)。工作区为 D:\IDEA\AI\wms-agent-demo，相邻 wms-service。已执行升级，禁止重复导入。sztrial 为仅保留源数量的匿名流程样本，sim37 为合成演练，default 未接入真实库存。审批只允许独立人工复核。下面是历史记录，旧 MySQL 步骤不适用。

# WMS AI Agent 新窗口交接 · V36

更新于 2026-12-16。请用简体中文，结论先行。先看本节和根目录 AGENTS.md，再按用户新问题继续。下方旧版记录仅供历史追溯。

## 下一步先确认新库是否已导入

用户要自行执行一份全量 SQL，让登录、菜单、权限和库存分析使用持久化 MySQL。已生成文件，尚无用户导入成功的证据。**不要重复执行、覆盖旧库或擅自连接生产库。** Java 默认数据库名已改成 std_wms_ai，不代表库表已创建、服务已重启或当前页面已连接新库。

| 项目 | 本机路径 | 交接前最近业务提交 |
|---|---|---|
| Agent、MCP、Vue 前端 | D:\AI\AI-Agent-demo | 0957344 安装工具，2145be5 诊断卡片 |
| Java WMS 服务 | D:\AI\wms-service | a241ab8 修改数据源库名，7080418 延期测算 |

两仓均在 codex/inventory-analysis。交接前工作区干净。新窗口先分别运行 git status -sb 和 git log -3 --oneline 核对。不要以旧目录、旧提交、已跟踪的 target/classes 或实验库为准。

### 本机交付物

- [可直接导入的全量 SQL](deliveries/mysql-full/local/std_wms_ai.sql) 在当前 Windows 本机，未提交 Git。MySQL 8.0.16+ 使用 UTF-8、遇错停止。脚本自行创建并选中 std_wms_ai，只适用于不存在该库的新安装。不要再叠加 V1～V25 或把 V36_preflight 当成建表脚本。
- [安装说明](deliveries/mysql-full/README.md) 与 [生成器](deliveries/mysql-full/New-WmsDatabase.ps1) 已入库。生成器读取相邻 Java 仓库正式发布 SQL。异机重新生成会产生另一套密码和 SQL，不可混用。
- 登录租户 default，仓库 WH001，账号 admin，角色 platform。用户本人可在本机私密 PowerShell 运行 .\deliveries\mysql-full\Show-InitialPassword.ps1 查看初始密码。admin.dpapi 绑定生成时的 Windows 账号。不要在聊天、日志、提交或截屏中暴露密码、校验值、服务令牌或 .env。
- 预期 36 张实体表、34 项菜单、5 个角色。平台管理员 31 项，冻结申请、冻结审批、运维监控需对应角色。其余角色 reader、requester、reviewer、monitor 初始未绑定业务账号。菜单来源为 sys_menu、sys_tenant_menu、sys_role_menu、sys_user_role 和前端 utils/navigation.ts 的注册过滤。Java AccountService 读取 sys_password、sys_user、sys_tenant，AccessService 最终判权。
- 未迁移 std_wms_flow 的历史业务或堆垛机设备表。没有生成虚构库存、采购订单、知识文档或日志。旧库数据归属需另行核对。

### 新库验收顺序

1. 确认用户是否已导入，若已导入，请用以下只读查询核对当前连接。若失败，先看首条错误，不要直接重跑全量脚本。

~~~sql
SELECT DATABASE() AS current_db, VERSION() AS server_version;
SELECT COUNT(*) AS base_tables FROM information_schema.tables
WHERE table_schema='std_wms_ai' AND table_type='BASE TABLE';
SELECT COUNT(*) AS registered_menus FROM std_wms_ai.sys_menu;
SELECT role_id, COUNT(*) AS granted_menus FROM std_wms_ai.sys_role_menu
WHERE tenant='default' GROUP BY role_id;
~~~

2. 核对 Java 的实际运行配置。SPRING_DATASOURCE_URL 和活动 profile 可能覆盖 application.yaml。关闭 Spring SQL 自动初始化及 WMS_BOOTSTRAP_ENABLED，移除 WMS_HEALTH_FILE。旧记录提示数据库凭据曾入库，尚未确认轮换。由负责人核查、轮换及改用外部密钥，勿打印配置原文。
3. 分开启动 Java、MCP、Agent、前端。默认端口分别为 8080、8001、8000、5173，启动前先检查占用。MCP 入口 python -m wms_mcp.server，Agent 在 backend 下使用 python -m uvicorn wms_agent.application:app --port 8000，前端 npm.cmd --prefix frontend run dev。核对 WMS_SERVICE_BASE_URL、MCP_SERVER_URL、WMS_SERVICE_TOKEN、MCP_ACCESS_TOKEN、WMS_JWT_KEY 是否配套。不要绕过鉴权。实际配置与启动尚未联验。
4. 在前端账号登录，确认 /api/system/ 经 Vite 代理到 Java、/api/agent/ 到 Agent，验证菜单、仓库、退出、审计日志及重启后仍存在。**scripts/start-lab.ps1 的 8010 页面是独立的临时 H2 演示环境**，不验证 MySQL。不要未经允许停止旧实例。
5. 新空库登录成功不代表库存可分析。按租户和仓库接入 wms_inventory、wms_health_day 最近30天、wms_health_lot、wms_health_order、wms_health_release 当日发布记录。填入实际租户与仓库后使用 [只读检查](deliveries/D-032-036/V36_preflight.sql)。不要伪造数据填补缺失。没有授权的真实脱敏数据，继续离线合成验证。

## 已交付能力及边界

- V9～V30 已有多租户、多仓、账户与菜单权限、知识中心、历史会话、库存健康与预警、作业分析、ABC、安全库存、补货、调拨申请和独立审批。部分功能仍属试点。知识向量化保持本地，允许现有模型回答，在线鉴权未确认恢复。
- V31～V36 支持只读经营诊断、按物料追问、归因证据、任务状态、结构化卡片和延期 1～7 天方案比较。属于限定业务规则与工具编排。持久化会话恢复文字，交互卡片需重新查询。尚无完整费用数据，不能宣称最优成本或真实节省。
- 验收问题可用“经营诊断，分析缺货原因和呆滞原因，对比加急与跨仓调拨方案”。合成 MAT002 按期缺 15，全部提前缺 0，延迟两天缺 35，延迟七天缺 65。若存在 5 件可调货源，延期两天调拨后缺 30。仅适用于对应样例。
- 口径已确认。批次库龄至少90天且物料近30天无出库计呆滞，按批次成本排名。周转率为30天出库成本除以日均库存金额。预测按30天日均未预占需求、确认在途日末入账。1～3天 P1、4～7天 P2、仅呆滞 P3。ABC 按出库成本累计前占比 80%/95%，同额同类。安全库存缺配置要明示。保持原有金额权限，预警仅站内。调拨审批后只生成待执行单，不扣库存。
- 推荐后续 V37～V42 经营驾驶舱、业务任务闭环、自动报告、决策复盘、前端通用体验、Agent 质量与成本管理。尚未实施，优先响应新窗口具体问题。

## 开发和验证

- 遵循 AGENTS.md 的 DEFINE → DESIGN → G1 → IMPLEMENT → VERIFY → G2。先读相关 deliveries 中 behaviors、decisions、contracts、tasks。Agent → 工具 → MCP → Java → 数据库。权限、库存业务计算、状态机、事务归 Java。高风险写操作必须提案并经人工审批。保留用户已有改动，完成后按既有要求提交并推送，排除凭据、local、target 等。
- 从仓库根目录可运行 backend\.venv\Scripts\python.exe -m pytest -q、npm.cmd --prefix frontend test、npm.cmd --prefix frontend run build、.\scripts\start-lab.ps1 -Verify。进入 backend 后运行 .\.venv\Scripts\python.exe -m evaluations.run。修改意图、工具时按项目要求验证意图和 MCP 契约。
- 上轮记录为 Python 207 项、离线评估测试 145 项、前端 20 项及两项联调通过，在线模型跳过 8 项含关键用例 1 项。本次交接未重跑。全量 SQL 的表结构和种子数据已在 H2 MySQL 模式适配事务语法后用 Java 实际登录、会话、菜单、退出和审计验证。未实测 MySQL 原生建库、真实业务数据、浏览器全流程或生产环境。
- 入口见 [V36 说明](deliveries/D-032-036/README.md)、[V19～V30 说明](deliveries/D-019-030/README.md)、[安装与验证](deliveries/mysql-full/README.md)。

---

## 历史归档 · 2026-12-14（以下不代表当前状态）

# WMS Agent 新窗口交接

更新于 2026-12-14。请用中文交流。用户希望持续迭代企业级仓储 Agent，能实际演示、验证并在面试中讲清代码、取舍和故障处理。最近完成 V2.1～V2.5 和 V3.0 核心功能。当前任务是交接，后续以新窗口的提问为准。

## 先处理凭据风险

交接时通过 git ls-remote 确认 Java 远程 main 已指向 610a61e。该提交包含本机数据库密码，涉及 src/main/resources/application.yaml 和 target/classes/application.yaml。此前“只在本地”的结论已经过时。应按凭据已暴露处理，优先轮换并使旧密码失效，检查访问记录，配置改用环境变量，停止跟踪 target。仅删除当前文件无法移除历史记录。尚未轮换或清理历史。不要在聊天、日志或文档中输出密码。改写共享历史前须与仓库负责人协调。

## 工作区与版本

| 项目 | 本机路径 | 交接时分支与提交 |
|---|---|---|
| Agent、前端、MCP | D:\IDEA\AI\wms-agent-demo | codex/inventory-analysis，2148324，已推送 |
| Java WMS | D:\IDEA\AI\wms-service | 当前 main 为 610a61e，交付分支 codex/inventory-analysis 为 0c4c64c，均在远程 |
| 采购推荐参考项目 | D:\IDEA\AI\xzh_purchase_agent | 仅作参考，未核实当前状态 |

两个交付分支均推送到各自 GitHub origin，未执行合并。Java 两个提交的差异在本地配置和 target 产物。继续开发前先查两个仓库的 git status -sb 与 git branch -vv。不要覆盖新改动，也不要直接从 Java main 推送本机配置。本文为本地交接文件。

## 开发约束

先读 [AGENTS.md](AGENTS.md) 及对应版本目录的 behaviors.md、decisions.md、contracts.md、tasks.md。非简单修改依次做 DEFINE → DESIGN → G1 → IMPLEMENT → VERIFY → G2。发现范围或既定行为冲突先报告。

- 调用链为用户 → Main Agent → SubAgent / Capability → Tool Calling → MCP → Java WMS API → 业务数据库。Agent、模型与 MCP 不直连业务库。PostgreSQL 检查点和审计属于 Agent 基础设施。
- Java 负责业务规则、权限最终判定、库存事务、幂等和一致性。高风险写入必须经过提案、独立人工审批、MCP 和 Java。禁止模型自动执行冻结等操作。
- 用户允许自行测试与重启应用。写操作用隔离数据，真实 LLM 评测用合成案例。业务修改补单测，MCP 修改补契约测试，Agent 和意图改动复跑对应评测、关键题和架构检查。每版保留设计与测试记录。

## 代码导航

以下 Python 路径以 backend/wms_agent 为起点。每版验收入口见 [V2.1～V3.0 联调说明](deliveries/releases/V21-V30.md)。

| 范围 | 已有实现 | 入口 |
|---|---|---|
| V1～2.0 | 规则优先、模型补充意图识别，补参、取消、业务切换、库存指标聚焦、异常降级 | apps/warehouse/agent/nodes/agent/intent_recognition.py、context_merge.py、agent/renderers/stock.py（相对 apps/warehouse） |
| V2.1 | 工具白名单、只读声明、超时、限并发、有限重试、熔断 | integrations/mcp/registry.py、client.py |
| V2.2 | 请求追踪、模型用量、可选计价、审计员指标接口 GET /api/ops/metrics | telemetry.py、infrastructure/container.py |
| V2.3 | 字段与数值校验、Judge 抽样、基线回归 | backend/evaluations 下的 run.py、answer.py、judge.py |
| V2.4 | HS256 JWT、角色、单实例绑定单租户单仓库、检查点隔离 | identity.py、dev_context.py、apps/warehouse/agent/service.py |
| V2.5 | 申请、查看提案、独立审批、签名、过期、库存快照、幂等和审计 | integrations/mcp/proposal.py、mcp-server/wms_mcp/tools/proposal.py、frontend/src/components/ApprovalPanel.vue、Java ProposalController.java |
| V3.0 | 本地文档授权、BM25 与同义词稀疏余弦融合、规则重排、引用、会话偏好、并行调查 | knowledge.py、apps/warehouse/agent/investigation.py |
| 补货 | 已有 Java 七日测算、SOP 精确查询和联合复核，未自动下单 | apps/warehouse/agent/advice.py、Java ReplenishmentService.java |

Java SQL 位于相邻项目 src/main/resources/db/release/。V25.sql 创建冻结提案表。新版直接冻结接口已禁用。未在真实业务库执行本轮 DDL 或写入。旧 8080 进程是否加载新代码需重新确认。

## 如何演示

从 Agent 根目录运行 PowerShell。先检查端口，历史启动状态不保证跨窗口持续。

~~~powershell
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 5173,8000,8001,8010,8080
~~~

- 现有开发链路为 http://127.0.0.1:5173 → Agent 8000 → MCP 8001 → Java 8080。此前重启了 8000 与 8001，核验后端 3.0.0 和开发身份。5173 没配置正式知识清单，/kb 会提示未检索到授权制度。开发身份无审批权。勿把演示制度当作真实业务依据。
- 如需启动，先用 IDEA 启动 Java，确认 PostgreSQL 可用，再分别在 mcp-server 和 backend 目录使用根目录虚拟环境执行下列命令，每个服务独立终端。

~~~powershell
# 在 mcp-server 目录
..\.venv\Scripts\python.exe -m wms_mcp.server
# 在 backend 目录，Windows 使用项目入口处理事件循环
..\.venv\Scripts\python.exe -m wms_agent.run
# 在项目根目录
npm.cmd --prefix frontend run dev
~~~

- 完整只读演示为 http://127.0.0.1:8010，使用独立 Java H2、模拟库存和制度、内存会话，约四小时退出。根目录执行 .\scripts\start-lab.ps1 可重启。模型配置来自 backend/.env。正式知识清单配置项为 WMS_KNOWLEDGE_MANIFEST，详见联调说明。
- 试问“MAT001被预占了多少”应只答预占 20。“为什么MAT002有100个库存却只有5个能用”应说明预占 80、冻结 15，不能凭空推断订单原因。输入 /kb 锁库、/investigate MAT001 冻结、综合调查 MAT001 补货、/memory 简洁、/memory 清除，观察引用与并行轨迹。

## 验收基线

上轮 Python 161 项、Agent 子集 101 项、规则意图 6 条、真实模型意图 8 条、关键题 4 条、回答规则 55 条、真实 Judge 抽样 5 条、前端 6 项和构建、8010 HTTP 7 条均通过。套件有重叠。真实模型为 deepseek-v4-flash。检索只有 7 条正例和 1 条负例，Recall@3 为 1，MRR 为 0.9286。H2 联调验证同一提案重复批准后可用库存从 100 减至 97 并保持 97。以上为历史结果，交接时未重跑。

~~~powershell
.\.venv\Scripts\python.exe -m pytest backend/tests mcp-server/tests -q
npm.cmd --prefix frontend test
.\scripts\start-lab.ps1 -Verify
# 仅在 8010 演示已启动时执行
.\.venv\Scripts\python.exe backend/tests/check_lab_http.py
Set-Location backend
..\.venv\Scripts\python.exe -m evaluations.retrieval
..\.venv\Scripts\python.exe -m evaluations.run --live
~~~

真实模型调用可能计费。Judge、身份配置、审批 API 与各版本测试见联调说明。面试素材见 [仓储与采购项目讲解](docs/06-interview-wms-procurement.md)，优先以代码与测试为准。

## 后续建议，尚未实施

1. 优先处置 Java 凭据风险。检查真实部署配置、SSO、MySQL 并发与事务隔离。当前仅验证 H2 MySQL 兼容模式。
2. 如继续 V3.0，先扩充真实授权制度评测集、无答案和越权用例，再比较本地稀疏基线与 Embedding、向量索引和神经重排的召回率、延迟及成本。
3. 会话偏好现为进程内缓存，30 分钟过期。后续可做可清除的长期记忆。当前多任务为确定性只读编排，动态规划与重规划待做。
4. 监控与熔断按进程生效，评测以 CLI 和 JSON 为主。集中监控、可视化评测和生产压测仍待建设。已有补货试点不等于 V4.0 全部完成。
