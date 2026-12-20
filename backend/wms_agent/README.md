# Agent 源码导航

从 application.py 找 HTTP 装配，从 bootstrap.py 找运行时依赖。生产入口为 python -m wms_agent.run。lab.py 只保留旧的隔离联调命令，实际实现位于 development/。

| 要改的内容 | 首选位置 | 责任边界 |
|---|---|---|
| HTTP 路由汇总、运行监控 | api/router.py、api/monitoring.py | 提取参数、检查访问范围、返回 DTO |
| 仓库 API | apps/warehouse/api/ | router.py 组合普通聊天、流式聊天、模型、知识、查询路由 |
| 仓库问答 | apps/warehouse/agent/ | service.py 进入已有流程，read_intent.py 分发只读查询 |
| 复合任务 | apps/warehouse/agent/planning/ | 根据下表定位节点和处理器 |
| 知识能力 | apps/knowledge/ | index.py 索引，splitting.py 切分，local_retrieval.py 本地检索，semantic.py 语义检索，rag.py 引用与问答 |
| 访问控制 | security/ | context.py 隔离当前身份，identity.py 处理认证与请求上下文，最终授权由 Java 返回 |
| 运行观测 | observability/ | context.py 请求范围，usage.py 用量和费用，middleware.py 采集，reports.py 聚合 |
| 运行库 | infrastructure/monitoring/repository.py | 按租户、仓库和时间存取技术记录 |
| 外部调用 | integrations/mcp/ | 客户端会话、工具调用、超时、结果转换。access.py 和 knowledge.py 分别适配授权和知识工具 |
| 工具供给 | 仓库根目录 mcp-server/、vcs-mcp-server/ | 在各自工程内注册工具并适配 Java API，禁止在 Agent 里再实现一份 |
| 业务权限、库存事务和设备模拟 | 独立 wms-service 工程 | Java 校验业务规则。VCS 演练结果始终标明来源 |

## 跟一遍复合问答

1. agent_stream_router.py 创建 SSE 会话，交给 AgentService。权限来自本次请求。
2. planning/routing.py 识别复合目标和允许范围。contracts.py 定义白名单、结构化模型和图状态。
3. planner.py 创建模型调用器，限制预算、补全明确目标。graph.py 只装配 plan → collect → verify → compose。
4. collection.py 负责并发限额、查询去重、取消和事件。handlers.py 的 create_handlers 为本次请求绑定读取器，调用前不会查询数据。处理器之间不共享不同请求的身份。
5. 设备与仓库运营联合诊断由 workflows/cross_domain_diagnosis/graph.py 组织，分别调用 subagents/device_analysis 和 subagents/warehouse_operation。诊断仅在证据满足条件时允许模型选择停止，或核对今日未完成入库或出库，首查有新增证据时可复核另一方向，每个方向最多一次。
6. synthesis.py 核验证据并合成回答。SSE 结束事件仅用本次执行记录生成摘要。

## 扩展示例

V66 的自动发现由 integrations/mcp/client.py 分页取回元数据，capabilities.py 维护分服务快照。管理端发现只表示可见。策略位于 registry.py，适配器位于 bindings.py。相同来源和契约可复用 binding，应用参数由 agent/capabilities/catalog.py 从原文和可信身份绑定。新契约先补独立适配和测试。禁止直接把远端描述、授权字段或未经校验的响应交给模型。

动态任务键由本次候选目录生成。与内建任务共用 handlers.py、collection.py、synthesis.py。无需把每个动态键写入静态 Capability 枚举。

新增一种内建只读任务时，先检查能否复用现有工具和处理器。需要新能力时同步更新 contracts.py 的允许值和标签、routing.py 的候选条件、handlers.py 的注册项。保持调度循环稳定。新读取器通过现有容器或 bootstrap.py 注入。测试至少覆盖正常、未授权、工具失败和未注册任务。

修改知识来源时按 KnowledgePort 提供 call 实现，在组合根注入 KnowledgeCenter。当前实现为 integrations/mcp/knowledge.py 的 KnowledgeClient。应用层不自行构造连接或读取令牌。

## 检查入口

在项目根运行 `backend/.venv/Scripts/python.exe -m pytest -q backend/tests/test_architecture.py backend/tests/test_structure63.py`。完整交付还需执行 AGENTS.md 规定的回归与评测。


## V80 口语复合查询

从 apps/warehouse/agent/ 下的 nodes/agent/intent_recognition.py 提取独立原文目标。capabilities/semantic.py 按本轮依赖生成可选目录，planning/planner.py 校验计划，planning/conditional.py 根据授权证据决定补查，state/reference.py 管理一次性补码。仅在请求范围内复用读取器。


## V85 目标核验

物料原文目标见 agent/state/goal.py，证据声明见 agent/capabilities/descriptor.py。本轮结果经 state/observation.py 投影，planning/coverage.py 核验，planning/replanning.py 只补一次未执行的绑定目标。路径相对 apps/warehouse，执行卡片复用原 SSE 完成事件。


## V90 执行计划和概览

复合请求经 planning/contracts.py 的 ExecutionPlan 校验。分类已有目标草案时 capabilities/semantic.py 在当前目录内验证，缺少草案时保留旧规划器。daily.py 维护概览检查项，planning/collection.py 按参数复用本轮结果，integrations/mcp/advice.py 注入批量读取，wms_mcp/tools/overview.py 通过原有 Java 单据接口转发。


## V91 知识检索诊断

apps/warehouse/api/agent_stream_router.py 为每次聊天绑定 apps/knowledge/diagnostics.py 的观察器。semantic.py 记录向量、检索和精排状态，rag.py 核对最终输入、引用编号和原文回退。只有完成事件包含本次授权来源预览。


### 业务和制度联合查询

`apps/warehouse/agent/planning/policy.py` 负责识别明确混合请求。口语多目标经意图模型和 `capabilities/semantic.py` 核对原文与可用能力。`planning/fusion.py` 复用知识中心检索、补查和生成，接收 Java 校验后的订单状态摘要。业务行由单据读取器直接展示，不进入综合回答提示词。审批条件仅作参考。


V103 在 `apps/warehouse/agent/capabilities/catalog.py` 注册企业知识检索。描述供模型选键，工厂按本轮请求绑定检索器。不得从模型读取身份或服务地址。


V104 的 apps/knowledge/references.py 按知识库、标题和版本聚合已核验引用。原件仅在点击时经 reference 操作访问，Java 每次重新鉴权。

## V105～V114 只读规划
在 apps/warehouse/agent 下，capabilities/descriptor.py 维护内置能力，semantic.py 根据请求绑定可用范围，search.py 在本地排序。planning 负责计划校验和有界执行，state/observation.py 生成供复核的证据摘要。新增能力先核对授权、输入输出和执行处理器。见 [评测与回退](../../deliveries/D-114/README.md)。

V115 在 planning/replanning.py 判断补查是否产生新证据，graph.py 仅在仍有调查目标时继续。见 [受控复核](../../deliveries/D-115/README.md)。

V116 在 capabilities/descriptor.py 的 search_phrases 维护本地口语短语。search.py 在本次允许的候选内排序，catalog.describe 保持精简。见 [检索验收](../../deliveries/D-116/README.md)。

## V117～V124 证据与动态规划
能力排序见 capabilities/search.py，逐目标选择见 capabilities/semantic.py。state/observation.py 投影本轮信号，planning/replanning.py 按目录决定可选补查，planning/hypotheses.py 交叉核验预占和冻结迹象。见 [评测与边界](../../deliveries/D-124/README.md)。

V125 在意图识别中区分自主调查与明确条件，planning/conditional.py 核对前置条件，planning/order_scope.py 按原文绑定同类单据的全仓和物料范围。见 [复合调查验收](../../deliveries/D-125/README.md)。

## V126～V127 按需发现与运营调查
capabilities/search.py 生成业务域预览并检索模型建议词。capabilities/semantic.py 根据当前身份复核候选。planning/investigation_guides.py 选择物料或运营调查指引，replanning.py 控制复核预算。见 [参考框架分析与验收](../../deliveries/D-127/README.md)。

## V130 独立业务 Skills

planning/investigation_guides.py 由授权证据形成待查范围，replanning.py 复用 LangGraph 决策循环。investigation_skills.py 对接 [业务 Skills 目录](apps/skills/README.md)，按授权候选组合方法。见 [D-130](../../deliveries/D-130/README.md)。

## V131～V135 业务方法发现与发布

planning/investigation_skills.py 匹配方法，evidence_gaps.py 和 hypotheses.py 负责本轮缺口和反证。apps/skills/publication.py 按仓生成请求快照，infrastructure/skill_versions.py 存储版本。见 [验收说明](../../deliveries/D-135/README.md)。

## V136 按范围组合读取

capabilities/descriptor.py 定义物料视图，semantic.py 在单一物料目标内验证组合。planning/routing.py 处理用户排除项，investigation_guides.py 重新核对证据范围，budget.py 按剩余资源决定能否继续。见 [V136](../../deliveries/D-136/README.md)。

## V137～V141 自主复核

planning/investigation_guides.py 区分当日活动和异常，routing.py 核验原文范围，hypotheses.py 构建并验证复合预测，budget.py 逐轮核对模型预算。apps/skills/catalog.py 支持多动作方法。见 [交付和验收](../../deliveries/D-141/README.md)。

## V142～143 决策校验与目标进度

planning/decision.py 校验已绑定选项与控制动作，coverage.py 投影进度。handover.py 用已有运营读取器生成当日交接前核对清单。见 [使用与边界](../../deliveries/D-143/README.md)。

仓库复核在 apps/warehouse/agent/planning 下由 investigation_skills 联合发现工具与方法，hypotheses 核验竞争预测，replanning 和 budget 约束临时故障后的独立补查。
