# WMS AI Agent 企业级目标架构设计图

日期：2026-10-13 ｜ 状态：PROPOSED（整体蓝图，非实现完成声明）

## 1. 目标与设计基线

业务目标：库存分析 Agent 通过 MCP 查询真实库存与库位，回答有依据，调用过程可见，错误被正确处理，已有业务流程无回归。重点建设 AI Agent 的执行、证据、工具治理与评估能力；复用现有 Java 系统的身份、权限和业务能力。

本文件把用户提供的技术架构草图展开为完整目标设计，不改变已经批准的行为和接口。基线为仓库 AGENTS.md，以及 `deliveries/D-001-inventory-analysis-enhance/` 下的 behaviors、decisions、contracts、tasks；其中 decisions 标记 G1 APPROVED、Implementation NOT STARTED。本蓝图不代表其中功能已经实现。

当前已批准的异常分析范围仅为 AVAILABLE_STOCK_LOW，调查 RESERVED_STOCK_HIGH、FROZEN_STOCK_HIGH。三项 MCP 工具为：

- `get_inventory_summary_evidence`
- `get_reservation_evidence`
- `get_freeze_evidence`

现有固定库存、库位查询按 D2/D16 保留 Node → Capability 路径；将库位查询迁入 MCP 需要单独定义契约和评审，不能直接加入上述三工具白名单。WCS、MES、RAG、审批写操作及分布式部署均为后续扩展。

推荐采用“模块化 Agent 应用 + 独立 MCP 适配服务 + 既有 Java 系统”的渐进方案。全放单进程便于演示但隔离较弱；立即拆成大量微服务会增加运维和一致性负担。下图是逻辑组件，组件数不等于服务器数，也不预设必须部署 12～16 个节点。

## 2. 全景逻辑架构

实线表示目标调用关系；虚线表示扩展或横切关系。是否已经实现应以代码和验收证据为准。

```mermaid
flowchart TB
    UI["Vue Web / 管理端<br/>对话、证据、SSE 调用面板、审批入口"]
    GW["API Gateway / BFF<br/>验证身份、建立可信上下文、限流、关联 Trace"]
    UI -->|"HTTPS + JWT/OIDC"| GW

    subgraph AG["AI Agent 应用边界"]
        API["Agent API<br/>会话 / 运行 / SSE"]
        MAIN["Main Agent / LangGraph<br/>意图、上下文、路由、执行状态"]
        SUB["InventoryAnalysisSubAgent<br/>受限规划与只读工具选择"]
        CAP["已有固定查询 Capability<br/>库存 / 库位兼容路径"]
        POLICY["Tool Registry + 执行约束<br/>白名单、Schema、预算、超时"]
        CLIENT["MCP Client Adapter<br/>连接、调用、错误归一化"]
        ASSEMBLE["确定性结果组装<br/>证据、冲突、状态、限制"]
        RENDER["回答渲染器<br/>模板兜底 / 可选 LLM 表述"]
        MODEL["LLM Gateway<br/>模型适配、配额、超时、成本"]
        STATE["StateStore Port<br/>不保存凭据"]
        API --> MAIN
        MAIN --> SUB --> POLICY --> CLIENT
        MAIN --> CAP
        CLIENT -->|"规范化证据"| ASSEMBLE --> RENDER --> API
        MAIN --> MODEL
        SUB --> MODEL
        RENDER -.-> MODEL
        MAIN --> STATE
    end
    GW --> API
    MODEL --> PROVIDERS["模型服务 / Ollama"]

    subgraph MCP["能力适配边界：禁止直接访问业务数据库"]
        WM["WMS MCP<br/>V1 三项只读证据工具"]
        WC["WCS MCP<br/>后续：设备与任务只读能力"]
        ME["MES MCP<br/>后续：生产只读能力"]
    end
    CLIENT --> WM
    CLIENT -.-> WC
    CLIENT -.-> ME

    subgraph JAVA["既有 Java 业务与安全边界"]
        IAM["身份 / 租户 / 权限 / 审批 API"]
        WMS["Java WMS Domain / Read API<br/>最终授权、库存规则、事务、一致性"]
        WCS["WCS API"]
        MES["MES API"]
        DB[("各业务系统数据库")]
        WMS --> DB
        WCS --> DB
        MES --> DB
    end
    GW --> IAM
    WM --> WMS
    CAP -->|"保留已批准兼容路径"| WMS
    WC -.-> WCS
    ME -.-> MES

    MAIN -.-> KNOW["Knowledge API / RAG<br/>独立检索服务，后续扩展"]
    KNOW --> KS[("向量索引 / 知识元数据 / 对象存储")]
    STATE --> SS["状态持久化服务<br/>提议：隔离存储访问"] --> PG[("PostgreSQL Checkpoints")]
    API -.-> CACHE["缓存与限流适配层 / Redis"]
    API -.-> OBS["Observability Port<br/>Trace / Metrics / 脱敏事件"]
    CLIENT -.-> OBS
    WM -.-> OBS
    WMS -.-> OBS
```

边界说明：Agent 决定“需要查什么、如何解释证据”；MCP 决定“如何映射工具参数到 Java API”；Java 决定“是否有权查询、库存事实是什么、业务是否允许执行”。Tool Policy 是防误用约束，不代替 Java 的最终权限判定。

图中的状态持久化服务是一项待确认的新 ADR。严格遵循禁止 Agent → Database 的规则，不在 Agent 中直接引入数据库访问。若后续希望使用 Runtime 进程内 PostgreSQL checkpointer，必须先明确现有禁止规则是否允许基础设施状态存储例外；不能默认放行。知识服务仅拥有知识索引和元数据，不得借此查询 WMS 业务表。

## 3. Agent 内部执行设计

```mermaid
flowchart TD
    IN["请求 + 服务端可信 RequestContext"] --> INTENT["Main Agent：识别意图"]
    INTENT --> MERGE["合并会话上下文<br/>user_message 为问题字段"]
    MERGE --> VALID{"参数与可信上下文完整？"}
    VALID -->|"缺物料"| ASK["澄清物料，不调用工具"]
    VALID -->|"缺身份或租户"| DENY["FAILED + error.traceId<br/>不伪造业务证据"]
    VALID -->|"完整"| ROUTE{"路由"}
    ROUTE -->|"固定库存 / 库位查询"| OLD["已有 Node → Capability"]
    ROUTE -->|"AVAILABLE_STOCK_LOW"| NODE["InventoryAnalysisNode"]
    ROUTE -->|"超出分析范围"| OUT["说明不支持，不推断新原因"]
    NODE --> PLAN["InventoryAnalysisSubAgent<br/>白名单内规划，禁止写工具"]
    PLAN --> GUARD["预算 / 去重 / 超时 / 熔断检查"]
    GUARD --> SUM["库存汇总证据：分析锚点"]
    SUM --> RES["预占证据"]
    SUM --> FREEZE["冻结证据"]
    RES --> COLLECT["收集三类 Evidence<br/>包含失败、无数据、版本与来源"]
    FREEZE --> COLLECT
    COLLECT --> AUTH{"存在 FORBIDDEN？"}
    AUTH -->|"是"| STOP["整体 FAILED<br/>不返回已收集的受限业务事实"]
    AUTH -->|"否"| CHECK["确定性冲突检测与结果组装"]
    CHECK --> RESULT["InventoryAnalysisResult<br/>唯一事实来源"]
    RESULT --> TEXT["模板 / 可选 LLM 渲染<br/>不得再调用工具或增加事实"]
    TEXT --> VERIFY{"表述符合结构化结果？"}
    VERIFY -->|"否 / 超时 / 错误"| FALLBACK["对同一 Result 使用模板兜底"]
    VERIFY -->|"是"| RESPONSE["结构化结果 + 回答 + 证据引用"]
    FALLBACK --> RESPONSE
```

预占、冻结两个证据维度可并行，使用同一 analysisId；单维度失败不覆盖另一个维度。Java 必须提供库存数值、业务评估与规则版本；Agent 不自行计算库存或判断业务阈值。

| 项目 | V1 约束 |
|---|---|
| 工具输入 | LLM 仅填写 material_code；身份、租户、仓库、凭据由可信传输上下文提供 |
| 工具集合 | 启动时必须恰好匹配三项批准工具；缺少、多出或出现写工具均拒绝启用 |
| 调用预算 | 最多 8 轮；同一分析的同工具、物料和上下文最多实际查询一次 |
| 超时 | 单次工具默认 10 秒；分析总期限默认 30 秒，可配置 |
| 重试 | 仅连接超时、502/503/504 可重试一次，退避 200ms，不能突破总期限 |
| 不重试 | 400/401/403/404/409/422、Schema 错误 |
| 熔断 | 连续 5 次可重试失败后开启 30 秒，可配置 |
| 关联标识 | requestId → analysisId → toolCallId → evidenceId → 结论引用 |
| 凭据 | 不进入 Prompt、ToolMessage、Checkpoint、日志、结果 |

## 4. MCP 查询与前端可见性时序

以下接口和 SSE 事件名是平台扩展提议，不宣称为已有 HTTP 契约。V1 如仅实现既有事件，应保持原兼容接口。

```mermaid
sequenceDiagram
    actor U as 用户
    participant FE as Vue / SSE 面板
    participant GW as Gateway / BFF
    participant A as Agent Runtime
    participant C as MCP Client
    participant M as WMS MCP
    participant J as Java WMS API
    participant D as WMS 数据库
    U->>FE: 分析某物料可用库存偏低
    FE->>GW: 提交请求 + 身份凭据
    GW->>GW: 验证身份，建立可信上下文
    GW->>A: 请求 + RequestContext
    A-->>FE: run.started / requestId
    A->>A: 参数校验、路由、计划、预算
    loop 批准的证据调用（受总期限限制）
        A-->>FE: tool.started（脱敏名称与状态）
        A->>C: call_tool + material_code
        C->>M: MCP 调用 + 受保护的身份上下文
        M->>J: 映射后的 Java API 请求
        J->>J: 最终权限、租户与仓库范围校验
        alt 授权成功
            J->>D: 业务查询
            D-->>J: 记录
            J-->>M: 权威事实、评估、版本、查询时间
            M-->>C: 标准证据或标准错误
            C-->>A: 校验后的 Evidence
            A-->>FE: tool.completed / tool.failed
        else 权限拒绝
            J-->>M: FORBIDDEN
            M-->>C: FORBIDDEN
            C-->>A: 终止分析标记
            A->>A: 清除待输出受限事实，终止剩余调用
        end
    end
    A->>A: 确定性组装 Result + 渲染 Answer
    A-->>FE: result.completed 或 run.failed
    FE-->>U: 回答、证据、限制与可见调用过程
```

SSE 只公开安全的执行摘要，不公开模型内部思维链、完整 Prompt、Token 或原始敏感响应。为满足任一 FORBIDDEN 时不暴露已收集事实，最终授权结果确定前只流式发送进度，不提前流出业务证据正文。

后续持久事件流建议包含 runId、eventId、sequence、type、timestamp、traceId、payload。重连按事件游标补发已保存事件，不能重跑工具以“重建界面”。事件读取也必须校验用户和租户权限；终态重复送达由前端按 eventId 去重。

## 5. 证据与错误处理设计

```mermaid
flowchart LR
    JAVA["Java 权威响应<br/>facts / assessment / ruleVersion"] --> ENV["Evidence Envelope<br/>来源、时间、版本、scope、状态"]
    ERR["超时 / 无数据 / 协议错误"] --> ENV
    ENV --> VAL["Schema 与来源校验"]
    VAL --> CONFLICT["数值冲突 / 时间或版本冲突检测"]
    CONFLICT --> ASM["确定性 Assembler"]
    ASM --> F["FACT<br/>Java 原始事实与评估"]
    ASM --> P["POSSIBLE_CAUSE<br/>有相关证据，未确认因果"]
    ASM --> UN["UNKNOWN<br/>缺失、失败、冲突或不足"]
    F --> R["InventoryAnalysisResult"]
    P --> R
    UN --> R
    R --> ANS["Answer<br/>引用 evidenceId，并保留限制"]
```

| 情况 | 系统处理 | 对用户的输出 |
|---|---|---|
| 三项证据范围均完成，包括合法 NO_DATA | SUCCESS | 完整说明已查范围；成功不等于确定根因 |
| 部分证据成功、部分超时或失败 | PARTIAL | 已知事实 + failedScopes + limitations |
| 没有有效证据 | FAILED | 错误码与 traceId，不编造结论 |
| 任意证据 FORBIDDEN | 整体 FAILED、停止剩余调用 | 不输出此前收集的受限业务事实 |
| 同一库存版本数值不同 | VALUE_CONFLICT，至少 PARTIAL | 保留相互引用的冲突证据，受影响结论 UNKNOWN |
| 版本或时间不一致 | TEMPORAL_CONFLICT，至少 PARTIAL | 说明无法形成同一时点的确定结论 |
| 没有 Java 权威业务评估 | 不由 LLM 补算 | 仅允许适当的 POSSIBLE_CAUSE / UNKNOWN |
| 模型渲染超时、出错或增加事实 | 丢弃渲染文本，模板重绘原 Result | 保留原结构化状态与证据 |

Evidence 的公共字段和枚举以已批准 contracts.md 为准；上图是责任关系，不能据此擅自新增响应字段。error.traceId 仅用于追查错误，不能当作业务证据。

## 6. 高风险写操作扩展：提案与人工审批

此链路不属于当前只读 V1。读 Agent 不绑定写工具；审批通过后由确定性执行器调用隔离的写 MCP。

```mermaid
sequenceDiagram
    actor U as 申请人
    participant A as Agent
    participant P as Java Proposal / Approval API
    actor H as 审批人
    participant E as 受控执行器
    participant M as 隔离的 Write MCP
    participant J as Java WMS Domain API
    U->>A: 提出调整、冻结、移库等请求
    A->>P: 创建 Proposal：动作、对象、参数、依据
    P->>P: 校验权限，持久化版本与审批状态
    P-->>A: proposalId / version / PENDING
    A-->>U: 展示具体提案，等待人工审批
    H->>P: 审批指定版本的提案
    P->>P: 审批权限、职责分离、过期校验
    P->>P: 事务记录审批及 Outbox 事件
    P-->>E: 已批准的 proposalId + version
    E->>P: 读取并核验可信审批记录
    E->>M: 固定参数 + 幂等键 + 审批引用
    M->>J: 映射请求，传递执行身份和审批引用
    J->>J: 重验当前权限、提案版本、审批、业务前置条件
    alt 仍满足执行条件
        J->>J: 幂等校验 + 事务执行 + 业务审计
        J-->>E: 执行结果（经 MCP 返回）
        E->>P: 记录终态
    else 权限变化、提案失效或库存变化
        J-->>E: 拒绝执行（经 MCP 返回）
        E->>P: 记录拒绝原因，必要时重新提案
    end
```

审批绑定准确动作、参数、对象和版本；修改参数使原审批失效。执行状态不明时先查询幂等执行结果，不能直接重复库存动作。Outbox 可以重复投递，通过 Java 幂等保证业务效果不重复，不宣称跨服务“恰好一次”。设备控制必须另行定义安全与审批规则，不能直接复用普通库存操作授权。

## 7. 知识与 RAG 扩展设计

```mermaid
flowchart LR
    SRC["授权知识源<br/>SOP / 手册 / 制度"] --> ING["异步接入任务<br/>解析、分类、脱敏、版本与 ACL"]
    ING --> OBJ[("原始文档对象存储")]
    ING --> META[("知识元数据与 ACL")]
    ING --> INDEX["分块 / Embedding / 索引"] --> VEC[("向量与全文索引")]
    A["Agent"] --> K["Knowledge API<br/>可信租户和用户上下文"]
    K --> ACL["访问范围校验与过滤"]
    ACL --> SEARCH["混合检索与重排"]
    META --> ACL
    VEC --> SEARCH
    SEARCH --> FILTER["再次检查 ACL / 文档版本 / 引用"]
    FILTER --> E["可追溯片段<br/>文档、页码或段落、版本"] --> A
```

检索结果进入模型前完成权限过滤，撤回文档或权限变更同步失效索引和缓存。知识内容属于不可信数据，不能修改系统指令或授权工具。RAG 解释流程、术语与制度；实时库存始终来自 Java API，不能用旧文档覆盖当前库存事实。该图不意味着当前三证据 V1 可以新增知识证据类型。

## 8. 运行状态、恢复与安全上下文

```mermaid
flowchart TB
    REQ["新请求 / 恢复请求"] --> AUTH["重新验证调用身份与租户范围"]
    AUTH --> RUN["Runtime<br/>runId / conversationId / 执行版本"]
    RUN --> PORT["StateStore Port"]
    PORT --> SVC["提议：独立状态持久化服务"]
    SVC --> PG[("PostgreSQL<br/>Checkpoint / 运行版本")]
    RUN --> EVENT["提议：运行事件服务"] --> ES[("事件记录 / 重连游标")]
    RUN --> OBS["Observability Port"] --> OTEL["Collector"]
    RUN --> CACHE["缓存适配层"] --> REDIS[("Redis<br/>限流、短时缓存")]
```

Checkpoint 保存已脱敏的对话状态、运行位置和必要证据引用；授权凭据通过每次请求重新注入。持久化业务证据需单独确认保留时间、字段最小化、加密和读取权限，不能默认无限保存。

会话与运行隔离键至少包含 tenantId、userId、conversationId；跨用户协作会话另行定义授权。缓存键还需包含仓库、工具、参数、数据版本及必要授权范围，不能只按物料编码缓存。缓存命中不能替代当前授权，不能把旧缓存包装成实时查询。

多副本恢复采用运行租约或版本比较防止同一 run 并发推进。恢复读分析时重新检查授权与证据时效；恢复写操作时查询 Java 幂等记录，禁止从 Checkpoint 自动重放副作用。SSE 连接断开与任务取消是不同事件；取消接口终止后续调度，尽力取消在途查询，但不宣称回滚已经完成的业务事务。

## 9. 部署拓扑与渐进拆分

```mermaid
flowchart TB
    B["浏览器"] --> IN["Ingress / API Gateway"]
    IN --> A1["Agent API + Runtime<br/>副本 A"]
    IN --> A2["Agent API + Runtime<br/>副本 B：规模需要时启用"]
    IN --> ADM["既有 Java 管理与审批服务"]
    A1 --> MCP["WMS MCP Service<br/>只允许访问指定 Java API"]
    A2 --> MCP
    MCP --> JAVA["既有 Java WMS 服务集群"] --> DB[("业务数据库")]
    A1 --> ST["状态与事件服务"]
    A2 --> ST
    ST --> PG[("持久状态存储")]
    A1 --> LG["LLM Gateway / 模型服务"]
    A2 --> LG
    A1 -.-> O["OTel Collector / Metrics / Logs"]
    A2 -.-> O
    MCP -.-> O
    JAVA -.-> O
```

开发阶段可在单机以多个进程运行，先验证一条只读链路；生产根据实际并发、Token 成本、连接数和故障目标扩容。Agent 与 MCP 独立部署可隔离凭据和故障；LLM Gateway 初期可为应用内模块，不必提前单独建服务。现有 Java 部署保持由其工程体系管理。

生产建议按运行并发、队列等待和工具延迟扩容，不能只看 CPU。共享状态、持久事件、运行互斥、连接排空和下游限流到位后，才有条件声称支持多副本恢复；部署两个副本本身不等于高可用。容量和 SLA 需基于真实压测定义，本设计不虚构数值。

## 10. 可观测性与评估闭环

```mermaid
flowchart LR
    EXEC["Agent / MCP / Java 执行"] --> PORT["结构化观测事件<br/>相关 ID、耗时、状态、错误码"]
    PORT --> TRACE["Trace：一次请求的完整工具链路"]
    PORT --> METRIC["Metrics：成功率、延迟、超时、成本"]
    PORT --> LOG["脱敏日志：定位故障"]
    EXEC --> FEEDBACK["用户反馈与问题案例"]
    FEEDBACK --> DATA["脱敏评估集 / 固定关键案例"]
    DATA --> EVAL["Intent / Agent / Critical Evaluation"]
    EVAL --> GATE["G2 发布门禁"]
    TEST["Unit / Integration / MCP Contract<br/>Architecture Rule"] --> GATE
    GATE --> RELEASE["发布并持续观察"]
    RELEASE --> EXEC
```

观测接口不直接写业务审计数据库。Java 业务审计记录业务行为与授权结果；Agent Trace 记录工具选择、调用结果和证据关联。两者通过相关 ID 连接，不能用模型解释代替审计事实。

关键验收案例包括：缺物料、缺可信上下文、跨租户和越权仓库、未知工具、写工具误注册、超时、部分失败、全部失败、无数据、事实与时点冲突、渲染幻觉回退、重复调用、SSE 重连，以及既有固定查询和业务流程回归。真实 Java 合同验证与离线 FakeModel 评估分开记录；仅 Mock 通过不能证明真实库存链路成立。

## 11. 实施演进路线与决策清单

| 阶段 | 交付重点 | 完成依据 |
|---|---|---|
| P0：落实已批准 V1 | 三工具 MCP、可信上下文、证据组装、正确错误处理 | 已批准 contracts + 全部门禁通过，提供真实 Java 契约验证证据 |
| P1：运行过程可见 | 稳定 SSE 事件契约、证据面板、Trace 关联 | 脱敏、越权读取、失败与重连测试；保持现有前端兼容 |
| P2：可恢复与多副本 | 状态服务、租约、事件持久化、容量控制 | 恢复、重复推进、断连与部署故障演练 |
| P3：能力扩展 | 单独评审库位 MCP，随后 WCS/MES 或 RAG | 每项能力独立 Tool 契约、权限边界、评估集 |
| P4：受控写操作 | Proposal、人工审批、隔离写 MCP、Java 幂等 | 越权、过期、撤销、重复消息、结果不明等关键案例 |

每阶段按 DEFINE → DESIGN → G1 → IMPLEMENT → VERIFY → G2 执行；不能将本整体蓝图视为后续阶段的实现授权或已批准接口变更。

需要在对应阶段评审的架构决策：

1. **状态存储边界**：优先独立持久化服务；是否允许进程内数据库 checkpointer 必须明确修改或解释现有规则。
2. **兼容路径边界**：既有 D2/D16 允许固定查询 Capability；是否最终全部迁移 MCP 需新 ADR，不在当前分析工具集中暗加库位工具。
3. **MCP 传输与身份委托**：独立部署建议使用 HTTP 传输；身份委托、服务认证、Token audience 与权限范围需对接现有 Java 安全体系。MCP 连接成功不代表业务授权成功。
4. **事件与状态契约**：新增 runId、重连、取消、恢复接口需单独确认 Schema、持久化期限和访问权限。
5. **新增分析证据**：RAG、WCS、MES 的结果不能自动混入已批准的三证据结果结构。

本次产物仅为设计文档，不修改业务代码、既有 Behavior、Architecture Decision 或接口。文档中的目标图并未经过部署验证，不据此声明 Unit、Integration 或 Evaluation 已通过。
