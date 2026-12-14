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
