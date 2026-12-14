# WMS Agent 代码结构与基础语法指南

本文对应当前仓库代码，面向希望从业务调用链读懂 Python、LangGraph 和异步程序的开发者。各知识点按“作用 → 代码位置 → 示例”组织。示例标注为“教学简化”时，只解释机制，不表示可以替换原实现。

当前系统提供库存查询、库位查询、库存分析和人工审批冻结。Java WMS 负责库存事务、最终权限和幂等；Python 负责理解、编排、解释、会话状态和审批审计。Java WMS 是外部服务，不在本仓库中。

## 1 阅读顺序

**作用：**先掌握程序如何启动，再跟踪一次请求，最后理解语言细节，避免一开始陷入工具类。

**示例阅读路线：**

1. `backend/wms_agent/run.py`：程序从哪里开始。
2. `application.py`、`bootstrap.py`：应用和依赖如何创建。
3. `apps/warehouse/api/agent_stream_router.py`：请求如何进入、结果如何返回。
4. `apps/warehouse/agent/service.py`：会话如何转为图调用。
5. `apps/warehouse/agent/graph/builder.py`：节点如何连接。
6. `apps/warehouse/agent/nodes/query/query_stock.py`：一条简单查询如何执行。
7. `apps/warehouse/subagents/inventory_analysis/agent.py`：模型如何循环调用工具。
8. `apps/warehouse/workflows/freeze_inventory/graph.py`：审批如何暂停和恢复。
9. 本文第 6～9 节：协程、会话、`yield` 和 Python 常用语法。

以上路径除第一项外均相对于 `backend/  /`。

## 2 目录结构与职责

### 2.1 仓库顶层

**作用：**区分运行代码、外部能力适配、设计资料和验证资料。

```text
AI-Agent-demo/
├─ backend/                 FastAPI、Agent、工作流和 WMS HTTP 接入
├─ frontend/                Vue 聊天页面和执行轨迹
├─ mcp-server/              独立 WMS 只读 MCP 服务
├─ architecture/            架构边界与 ADR 决策记录
├─ specs/                   按业务能力组织的行为规格
├─ deliveries/              交付需求、行为、契约、决策和任务记录
├─ backlog/                 尚待明确或实施的需求
├─ docs/                    学习说明、设计与实施计划
├─ AGENTS.md                项目开发规则
├─ README.md                项目总览，含早期版本说明
├─ VERIFICATION.md          历史验证报告，不代表当前代码验收结果
├─ pytest.ini               后端与 MCP 测试的统一发现配置
└─ docker-compose.yml       前端和后端容器编排
```

**示例：**想知道“库存分析应该怎么表现”读 `specs` 或相关 `deliveries`；想知道“当前实际怎样表现”读运行代码和测试。需求文件存在，不意味着需求已经实现。归档 ZIP 也不是启动入口。

### 2.2 后端应用与基础设施

**作用：**把 Web 入口、资源生命周期、业务模块和外部系统接入分开。

```text
backend/
├─ requirements.txt                    Python 依赖声明
├─ .env.example                        环境配置模板
├─ sql/001_approval_audit.sql           审批审计表初始化
├─ tests/                              自动化测试及 manual 手工入口
├─ docs/architecture/                  后端架构说明及历史决策
└─ wms_agent/
   ├─ run.py                           Uvicorn 启动与 Windows 事件循环
   ├─ application.py                   FastAPI 应用工厂
   ├─ config.py                        配置读取与运行时必填校验
   ├─ bootstrap.py                     跨模块装配及资源释放
   ├─ api/                             总路由、健康检查
   ├─ infrastructure/container.py      模型、PostgreSQL Checkpoint、审计连接池
   ├─ integrations/
   │  ├─ wms/                          库存与库位 HTTP Client、配置与装配
   │  └─ mcp/                          MCP 会话、发现、参数校验和结果转换
   └─ apps/warehouse/                  仓储业务应用
```

**示例：**WMS HTTP 响应字段改变时，首先检查 `integrations/wms` 的映射；调整 Agent 路由时检查 `apps/warehouse/agent`，不要把二者混进 Controller。

### 2.3 仓储业务模块

**作用：**让“接收请求”“决定流程”“调用能力”“访问外部服务”各有位置。

```text
apps/warehouse/
├─ container.py                  组合仓储应用内部服务
├─ api/
│  ├─ router.py                  聚合仓储路由
│  ├─ chat_controller.py         普通聊天及 Checkpoint 调试接口
│  ├─ agent_stream_router.py     SSE 事件流与取消清理
│  ├─ freeze_inventory_controller.py  冻结启动与审批恢复接口
│  ├─ dependencies.py            从 app.state 获取应用服务
│  └─ dto/                       HTTP 请求与响应模型
├─ models/                       库存查询及冻结业务数据结构
├─ ports/                        外部库存、库位能力的 Protocol 契约
├─ services/                     查询服务与冻结执行服务
├─ audit/                        审批模型、审计服务和数据库 Repository
├─ agent/
│  ├─ container.py               Capability、Tool、SubAgent、主图装配
│  ├─ service.py                 会话输入、图调用和状态读取
│  ├─ state/                     主图状态及意图模型
│  ├─ graph/                     主图节点连线、条件路由
│  ├─ nodes/agent/               识别、上下文合并、校验、补问、分析节点
│  ├─ nodes/query/               固定库存与库位查询节点
│  ├─ nodes/workflow/            工作流节点相关代码，实际绑定看 builder.py
│  ├─ capabilities/              库存、明细、库位能力与冻结工作流适配
│  ├─ tools/                     暴露给模型的本地查询工具
│  ├─ events/                    当前流式 API 的事件模型、发布器和编码器
│  ├─ models/                    保留的历史事件模型
│  ├─ token_buffer.py            Token 合批辅助类
│  ├─ tool_execution_tracker.py  工具计时辅助类
│  └─ agent_event_factory.py      保留的事件工厂
├─ subagents/inventory_analysis/
│  ├─ agent.py                   有界工具调用循环与证据汇总
│  ├─ prompt.py                  分析提示词
│  └─ tool_runner.py             工具执行、超时、结果规范化和事件
└─ workflows/
   ├─ container.py               工作流装配
   └─ freeze_inventory/
      ├─ graph.py                冻结计划、审批、审计、执行、取消
      └─ service.py              API 与 Agent 共用的 start/resume 入口
```

**示例：**`query_stock` Node 决定本次查询如何更新图状态；`StockQueryCapability` 暴露可复用查询能力；`WmsQueryService` 调用库存 Port；HTTP Client 把 Java 返回字段转为 Python 模型。它们不是四份库存计算逻辑。

文件存在不等于位于当前主链路。当前 SSE 由 `agent/events` 主动发布事件；不能根据历史辅助类推断主链路仍使用 `astream_events()` 或 Token 合批。

### 2.4 前端与 MCP 服务

**作用：**前端负责交互和展示；MCP 服务负责将标准工具调用转换为 Java WMS HTTP 请求。

| 目录或文件 | 职责 |
|---|---|
| `frontend/src/main.ts` | 挂载 Vue 应用 |
| `frontend/src/App.vue` | 聊天输入、会话、消息和执行状态 |
| `frontend/src/components/AgentTimeline.vue` | 展示执行阶段及工具轨迹 |
| `frontend/src/services/agent.ts` | POST 请求、读取响应流、转交事件 |
| `frontend/src/utils/sseParser.ts` | 缓存网络分片，解析完整 SSE 帧 |
| `frontend/src/utils/agentExecution.ts` | 将事件转换为可展示的执行状态 |
| `frontend/src/types/` | TypeScript 数据类型 |
| `frontend/vite.config.ts` | 开发服务与 `/api` 代理 |
| `frontend/nginx.conf` | 容器内页面服务与反向代理 |
| `mcp-server/wms_mcp/server.py` | 创建 FastMCP 服务及生命周期 |
| `mcp-server/wms_mcp/tools/inventory.py` | 注册库存、库位工具 |
| `mcp-server/wms_mcp/clients/wms_client.py` | 调用 Java API 和检查响应 |
| `mcp-server/tests/` | MCP 侧契约与调用测试 |

**示例：**页面显示一次库存工具耗时，不是页面重新查库存，而是消费后端 `tool_end` 事件中的结果和耗时。

## 3 核心技术

**作用：**每项技术解决一个明确问题，理解它们的分工比记住库名更重要。

| 技术 | 作用 | 本项目中的例子 |
|---|---|---|
| Python 3.11+ | 后端语言，支持异步语法和类型标注 | `asyncio.Runner`、`asyncio.timeout` |
| FastAPI | HTTP 路由、参数验证、依赖获取和生命周期 | `@router.post`、`Depends` |
| Uvicorn / ASGI | 运行异步 Web 应用 | `run.py` 中 `Server.serve()` |
| Pydantic | 运行时验证输入，定义结构化输出 | `ChatRequest`、`IntentResult` |
| LangGraph | 用 State、Node、Edge 编排有状态流程 | 主 Agent 图与冻结图 |
| LangChain / ChatOpenAI | 访问兼容模型服务，绑定工具与结构化输出 | `bind_tools`、`with_structured_output` |
| Tool Calling | 模型提出工具名称和参数，由程序执行 | 分析时查询库存组成和库位 |
| MCP / FastMCP | 独立服务提供标准化工具发现和调用 | Streamable HTTP `/mcp` |
| jsonschema | 验证远端工具的参数 Schema 与调用参数 | `Draft202012Validator` |
| httpx | 异步调用 WMS 和 MCP HTTP 接口 | `AsyncClient.get/post` |
| PostgreSQL / psycopg | 保存图状态与审批审计 | `AsyncPostgresSaver`、连接池 |
| asyncio / ContextVar | 协程调度、事件队列、请求上下文 | SSE 发布与消费 |
| SSE | 在一条 HTTP 响应中持续向页面推送事件 | `StreamingResponse` |
| Vue 3 / TypeScript / Vite | 响应式页面、类型检查、开发构建 | `ref`、事件解析、开发代理 |
| pytest / Vitest | 后端及前端自动化验证 | MockTransport、SSE 解析测试 |
| Docker Compose / Nginx | 打包前后端及转发请求 | 根目录 Compose 与前端 Nginx |

**示例：**LangGraph 决定下一节点，httpx 执行网络请求，PostgreSQL 保存流程状态，SSE 把进度发回页面；这四项技术分别解决编排、通信、持久化和展示问题。

## 4 启动与资源生命周期

### 4.1 启动入口

**作用：**启动 Web 服务，并为 Windows 的异步 PostgreSQL 驱动选择兼容事件循环。

**位置：**`backend/wms_agent/run.py`。

**示例：**在当前项目已准备好虚拟环境、依赖和 `.env` 后执行：

```powershell
cd D:\AI\AI-Agent-demo\backend
.\.venv\Scripts\python.exe -m wms_agent.run
```

`-m` 按模块运行，保证包导入路径正确。不要直接双击包内 Python 文件，也不要把 `application.py` 和 `run.py` 当成两个独立服务。

```text
run.py
  → asyncio.Runner 创建事件循环
  → Uvicorn 加载 wms_agent.application:app
  → create_app 创建 FastAPI
  → lifespan 启动
  → create_runtime 装配依赖
  → 对外处理 HTTP 请求
  → 服务退出时清理资源
```

`application.py` 在导入时创建应用对象；真实连接的初始化发生在 lifespan 中。导入成功不等于数据库、WMS 或模型联通。

### 4.2 组合根与生命周期

**作用：**集中创建共享资源，按依赖顺序装配，并在退出或部分初始化失败时释放。

**位置：**`bootstrap.py`、`infrastructure/container.py`、`integrations/wms/container.py`。

**示例，教学简化：**

```python
@asynccontextmanager
async def create_runtime(settings):
    async with AsyncExitStack() as stack:
        infrastructure = await stack.enter_async_context(
            create_infrastructure_container(settings)
        )
        wms = await stack.enter_async_context(create_wms_integration(settings.wms))
        warehouse = create_warehouse_container(
            inventory_client=wms.inventory_client,
            location_client=wms.location_client,
            chat_model=infrastructure.chat_model,
            checkpointer=infrastructure.checkpointer,
            audit_service=make_audit_service(infrastructure.audit_pool),
        )
        yield ApplicationRuntime(warehouse)
```

`make_audit_service` 在此仅代表构造审计服务，正式代码直接创建 Repository 和 Service。当前正式代码在 MCP 模式下还会先发现工具。

`stack` 记录已进入的资源上下文，退出时反向清理。普通 Service 借用 Client，不应随意关闭共享 Client。

### 4.3 配置与启动依赖

**作用：**将不同环境的地址、凭据与代码分离。

**位置：**`config.py`、`backend/.env.example`、`mcp-server/README.md`。

**示例：**

```dotenv
LLM_BASE_URL=https://your-model-service/v1
LLM_API_KEY=replace-with-your-key
LLM_MODEL=your-tool-calling-model
CHECKPOINT_DB_URI=postgresql://user:password@localhost:5432/agent
WMS_SERVICE_BASE_URL=http://localhost:8080
INVENTORY_TOOL_SOURCE=local
```

以上是假地址和占位值。后端从 `backend/.env` 加载配置，已有系统环境变量优先。`AUDIT_DB_URI` 留空时使用 Checkpoint 数据库地址，但审计连接池独立管理。审计表需执行 SQL 初始化，Checkpoint 表在启动时由 Saver 初始化。

`local` 表示本进程工具通过 HTTP 调 Java WMS，不表示 Mock 数据或本地库存数据库。

## 5 核心设计与业务调用链

### 5.1 主 Agent 的状态图

**作用：**把语言理解与后续流程拆开，使用明确节点处理补参、查询、分析和审批。

**位置：**`agent/graph/builder.py`、`agent/state/agent_state.py`。

**示例：**

```mermaid
flowchart TD
    A[用户消息] --> B[意图识别]
    B --> C[合并历史上下文]
    C --> D[参数校验]
    D --> E[条件路由]
    E --> F[库存查询]
    E --> G[库位查询]
    E --> H[库存分析子 Agent]
    E --> I[冻结审批工作流]
    E --> J[补问或未知请求]
```

Node 接收状态，返回要更新的字段；Edge 决定下一步。当前主图的普通状态字段没有声明累加 reducer，相同字段通常由新值更新，不能假定列表会自动追加。

```python
async def example_node(state):
    return {"status": "SUCCESS", "answer": f"正在处理 {state['material_code']}"}
```

该教学节点只返回局部更新，不需要重新构造完整 State。

### 5.2 意图识别与上下文合并

**作用：**模型提取当前轮明确表达的信息，确定性代码决定如何使用历史参数，减少模型擅自猜参数。

**位置：**`nodes/agent/intent_recognition.py`、`context_merge.py`、`parameter_validation.py`。

**示例：**

```text
第一轮：帮我冻结 MAT001
识别：FREEZE_INVENTORY，material_code=MAT001，quantity=None
校验：缺数量 → 补问

第二轮：30 个
识别：结合 pending_intent 理解为冻结，当前轮 quantity=30
合并：按上下文规则沿用 MAT001
校验通过 → 生成冻结计划
```

`turn_material_code` 表示当前轮识别结果，`material_code` 表示合并后的业务上下文，二者职责不同。

### 5.3 Capability 与端口适配器

**作用：**能力可供固定 Node 和 Tool 复用，业务服务依赖契约，外部 Client 负责 HTTP 和数据转换。

**位置：**`agent/capabilities`、`services`、`ports`、`integrations/wms`。

**示例：**

```text
固定查询：Node → Capability → WmsQueryService → InventoryPort → HTTP Client → Java
本地分析：SubAgent → Tool → Capability → WmsQueryService → HTTP Client → Java
MCP 分析：SubAgent → StructuredTool → MCP Client → MCP Server → Java
```

普通查询与冻结目前没有全部迁移到 MCP。统一 MCP 调用链是项目规则中的目标，不能把目标描述成已完成状态。

Agent 基础设施直接存储的是 Checkpoint 和审批审计；它不应直接访问 WMS 库存业务表。审计库和库存业务库必须在职责上区分。

### 5.4 库存分析与 Tool Calling

**作用：**针对“为什么”等问题，由模型选择查询，再基于工具事实组织解释。

**位置：**`subagents/inventory_analysis/agent.py`、`tool_runner.py`。

**示例，教学简化：**

```python
model = chat_model.bind_tools(tools)
response = await model.ainvoke(messages)
for call in response.tool_calls:
    result = await execute_tool(
        tool_map.get(call["name"]), call["name"], call["args"], timeout=20
    )
    messages.append(ToolMessage(
        content=json.dumps(result, ensure_ascii=False),
        tool_call_id=call["id"],
    ))
```

模型返回调用意图，Python 真正执行工具。`ToolMessage.tool_call_id` 用来把结果对应回模型的调用。

正式循环默认最多 8 轮、16 次工具调用，工具超时 20 秒、模型调用超时 60 秒；MCP 层还有自己的超时。当前工具循环逐项 `await`，不是并行执行。

成功工具结果形成 `E1`、`E2` 等证据，附来源和查询时间。无有效证据返回 `INSUFFICIENT_EVIDENCE`；部分工具失败且已有证据时可返回 `PARTIAL`；模型异常返回 `SYSTEM_FAILED`。存在证据不等于每一句模型推论都被形式化验证，跨接口查询也不是同一事务快照。

### 5.5 MCP 发现和调用

**作用：**把工具提供方独立部署，同时约束可调用工具与参数。

**位置：**`integrations/mcp/client.py`、`mcp-server/wms_mcp/`。

**示例：**启动发现仅接受 `wms_query_stock` 和 `wms_query_locations`，要求输入包含字符串 `material_code`。Schema 不匹配或缺少工具时后端启动失败，不静默改走本地工具。

```text
发现工具 → 校验白名单和 JSON Schema → 包装 StructuredTool
模型选工具 → 校验参数 → 创建 MCP 会话 → 调用 → 映射标准结果 → 关闭会话
```

当前发现和每次调用分别初始化会话，不跨请求共享 MCP 用户上下文。MCP 工具没有冻结写操作。

### 5.6 冻结审批与幂等

**作用：**先形成可审批计划，获得人工决定后才调用 Java 写接口，并记录审批。

**位置：**`workflows/freeze_inventory/graph.py`、`service.py`、`services/freeze_execution_service.py`。

**示例：**

```text
prepare_freeze：查询实时库存并检查申请
  ├─ 查询失败或数量不满足 → 结束
  └─ approval：interrupt 暂停
       → 人工提交 resume
       → audit_approval：先保存审批记录
       ├─ approved=True → execute_freeze → Java WMS
       └─ approved=False → cancel
```

幂等键为 `FREEZE_INVENTORY:{流程实例ID}`。恢复已经完成的流程时服务返回原结果；审计通过数据库唯一冲突处理避免重复记录。最终库存幂等仍由 Java 保证。

计划生成时的库存检查只是前置检查，审批等待期间库存可能改变，Java 必须在执行时重新检查。审计写入、外部 WMS 写入、Checkpoint 不构成跨系统原子事务。

目前前端显示等待审批事件，批准和拒绝通过后端 `/api/workflow/freeze/resume` 接口恢复。审批人字段存在，不等于已建立可信用户认证与权限链路。

## 6 线程 协程 会话和并发

### 6.1 五个容易混淆的概念

**作用：**区分执行调度单位与业务状态标识，避免以为每个聊天会话都占一个系统线程。

| 概念 | 含义 | 当前项目对应 |
|---|---|---|
| 进程 | 有独立内存的程序实例 | 后端服务、独立 MCP 服务 |
| 操作系统线程 | 系统调度的执行单元 | 不能用 `thread_id` 推断线程数量 |
| 事件循环 | 调度协程和 I/O 就绪事件 | `asyncio.Runner` 创建的 loop |
| Task / 协程 | 可挂起和恢复的异步工作 | `execute_agent()` 与 SSE 消费 |
| LangGraph thread_id | 保存和查找图状态的逻辑标识 | 聊天会话 ID 或冻结流程 ID |

**示例：**两个用户 A、B 可以在同一事件循环中交替处理网络等待，并分别以 `chat-A`、`chat-B` 保存状态。这不是为每个用户创建一个 Python Thread。

当前入口没有显式配置多 worker，也没有自建业务线程池。运行库内部仍可能使用线程；“采用 asyncio”不等于整个进程绝无其他线程。

### 6.2 async 和 await

**作用：**等待网络或数据库时挂起当前协程，让事件循环有机会处理其他任务。

**位置：**WMS Client、图调用、SSE、审计数据库访问。

**示例，教学简化：**

```python
async def query(client):
    response = await client.get("api/wms/inventory/MAT001")
    return response.json()
```

调用 `query(client)` 得到协程对象；`await query(client)` 驱动它执行并取得结果。`await` 不是创建线程，也不是后台执行后立刻返回最终结果。

```python
# 教学对比：顺序等待
stock = await query_stock()
locations = await query_locations()

# 教学对比：并发调度，仅适用于相互独立的任务
stock, locations = await asyncio.gather(query_stock(), query_locations())
```

第二种不是当前分析循环的实现。异步函数内的大量 CPU 运算或同步阻塞调用仍会阻塞事件循环，不能仅加 `async` 就变快。

### 6.3 SSE 的生产者和消费者

**作用：**Agent 边运行边产生进度，HTTP 响应边消费边发送，不必等所有业务结束才显示。

**位置：**`api/agent_stream_router.py`、`agent/events/event_publisher.py`。

**示例，抽取当前逻辑：**

```python
task = asyncio.create_task(execute_agent())
while (event := await publisher.queue.get()) is not None:
    yield encode_sse(event)
```

```text
execute_agent Task → publish(event) → asyncio.Queue
                                          ↓
浏览器 ← HTTP SSE ← events 异步生成器 ← queue.get()
```

`create_task` 调度 Agent 协程，当前协程继续消费队列。队列为空时 `get()` 挂起等待，不是不断空转。`None` 是内部结束哨兵，不发给浏览器。

正式代码在 `finally` 中取消尚未完成的 Agent Task，并等待它清理。取消本地协程不意味着已经到达 Java 的写请求可以撤销。

当前队列是无界 `asyncio.Queue()`，没有实现有界队列背压；多 worker 下队列也不共享。

### 6.4 ContextVar 请求上下文

**作用：**深层 Node 能获得当前请求的 Publisher，而不必每一层传参，也避免普通全局变量把用户事件混在一起。

**位置：**`agent/events/event_context.py`。

**示例，教学简化：**

```python
current = ContextVar("publisher", default=None)
token = current.set(publisher)
try:
    await service.chat(conversation_id="chat-A", message="查询 MAT001")
finally:
    current.reset(token)
```

这里 `token` 是恢复上下文用的凭据，不是模型 Token。创建新 Task 时上下文通常复制到新 Task；其中引用的可变对象不会自动深拷贝。当前每个 HTTP 请求单独创建 Publisher，才实现请求事件隔离。

ContextVar 不代替数据库权限，也不自动解决共享业务对象的并发写入。

### 6.5 会话和流程标识

**作用：**分别关联持续对话、一次请求、一次冻结申请和一次工具执行。

| 字段 | 生命周期 | 示例 |
|---|---|---|
| `conversationId` | 多轮聊天保持相同 | `chat-A` |
| `requestId` | 每次 HTTP 聊天请求新建 | `request-1`、`request-2` |
| `workflowInstanceId` | 一次具体业务申请 | `freeze-X` |
| `toolCallId` | 分析工具的一次执行 | 同工具两次调用也有不同 ID |
| `eventId` / `sequence` | 单条事件 / 当前请求内序号 | 用于识别与排列事件 |

**位置：**`agent/service.py`、事件模型、冻结工作流适配器。

**示例：**

```python
# 主 Agent：thread_id 的含义是聊天会话
config = {"configurable": {"thread_id": conversation_id}}

# 冻结图：thread_id 的含义是具体冻结流程实例
config = {"configurable": {"thread_id": workflow_instance_id}}
```

同一聊天可以产生不同冻结申请，不能把会话 ID 永远当成冻结幂等键。每轮聊天入口会清空旧分析证据和活动流程字段，以免把上轮证据或流程误当作本轮结果。

### 6.6 Checkpoint 与并发限制

**作用：**保存图状态和待执行位置，为多轮补参、审批恢复和状态查询提供基础。

**位置：**`infrastructure/container.py`、`agent/service.py`、冻结 `service.py`。

**示例：**调用 `graph.aget_state(config)` 获取当前快照，`graph.aget_state_history(config, limit=100)` 异步遍历历史。

Checkpoint 不是“把进程内所有 Python 对象存盘”，也不是长期知识库。数据库中的状态不会自动让同一会话的两个请求安全串行化。

当前没有专门的同会话请求锁或跨进程冻结锁。相同会话/流程的并发写入仍需调用方串行化，生产场景需另行设计协调机制；不能凭已有持久化宣称分布式并发安全。

## 7 yield 及生命周期语法

### 7.1 普通 yield

**作用：**每次产出一个值并暂停函数，保留局部变量和执行位置，下次取值时继续。与 `return` 一次结束函数不同。

**示例，独立教学代码：**

```python
def steps():
    yield "开始"
    yield "查询完成"
    yield "结束"

iterator = steps()             # 此时函数体尚未开始执行
print(next(iterator))          # 开始，停在第一个 yield
print(next(iterator))          # 查询完成
print(list(iterator))          # ['结束']，消费剩余值
```

包含 `yield` 的普通函数调用后返回生成器。`yield` 不创建线程，不自动做网络发送，也不表示事务提交。

### 7.2 async def 中的 yield

**作用：**创建异步生成器，可以一边异步等待，一边逐项产出数据。消费方使用 `async for`，不能把异步生成器本身当作普通协程直接 `await`。

**位置：**SSE 路由中的 `events()`。

**示例，教学简化：**

```python
async def events(queue):
    while True:
        event = await queue.get()
        if event is None:
            break
        yield encode_sse(event)

# FastAPI 将异步生成器交给 StreamingResponse 消费
return StreamingResponse(events(queue), media_type="text/event-stream")
```

每次 `yield` 把一段内容交给响应消费者，框架再通过 HTTP 发送；代理或网络缓冲仍可能影响实际到达时间。完整生产代码还需要取消和清理逻辑。

### 7.3 asynccontextmanager 中的 yield

**作用：**把“进入时初始化”和“退出时释放”写在一起，中间通过 `yield` 把资源借给 `async with` 的代码块。

**位置：**`bootstrap.py`、WMS container、MCP `session()`。

**示例，独立教学代码：**

```python
from contextlib import asynccontextmanager
import httpx

@asynccontextmanager
async def open_client():
    client = httpx.AsyncClient()
    try:
        yield client
    finally:
        await client.aclose()

async def example():
    async with open_client() as client:
        response = await client.get("https://example.com")
```

顺序：运行到 `yield` → 把 `client` 赋给 `as client` → 执行代码块 → 离开代码块 → 执行 `finally` 清理。`finally` 保证代码块抛异常时也尝试清理；不是只要写在 `yield` 后就一定执行。

此类上下文管理器正常路径应只 `yield` 一次，不能像 SSE 一样反复产出多条事件。

### 7.4 FastAPI lifespan 中不带值的 yield

**作用：**标记应用启动完成，让框架开始处理请求；退出时进入关闭阶段。

**位置：**`bootstrap.py` 的 `create_lifespan`。

**示例，抽取当前结构：**

```python
@asynccontextmanager
async def lifespan(app):
    async with runtime_factory(settings) as runtime:
        app.state.runtime = runtime
        try:
            yield
        finally:
            del app.state.runtime
```

这里的 `yield` 没有返回业务数据，而是在应用整个服务期内暂停生命周期函数。它不是为每条请求执行一次。

### 7.5 yield 与 LangGraph interrupt 的区别

**作用：**区分内存中的执行暂停和可持久化业务审批暂停。

| 机制 | 用途 | 恢复方式 |
|---|---|---|
| `yield` | 逐项产值或借出资源 | 生成器消费者继续读取或上下文退出 |
| `await` | 等待异步结果 | 被等待操作完成或取消 |
| `interrupt(...)` | 暂停图并交出审批内容 | 使用相同图状态标识提交 `Command(resume=...)` |

**示例，教学简化：**

```python
decision = interrupt({"materialCode": "MAT001", "quantity": 30})
# 恢复时传回的数据成为 interrupt 的返回值
return {"approved": decision["approved"]}
```

审批等待不需要保持原 HTTP 连接。LangGraph 恢复时可能重新运行暂停节点中 `interrupt` 之前的代码，因此该位置不应放不可重复的外部写操作。项目把实际冻结放在审批后的独立节点。

## 8 项目中常见的 Python 语法

### 8.1 包 导入和模块入口

**作用：**组织代码并区分被导入与直接作为入口执行。

**示例：**

```python
from .config import McpSettings          # 相对当前包导入
from wms_agent.config import Settings    # 从顶层包导入

if __name__ == "__main__":
    main()
```

`__init__.py` 常用于标识和组织包，可以为空。项目配置文件不会因为和代码同目录就自动加载，加载行为由 `load_settings()` 决定。

### 8.2 类型标注和可选值

**作用：**说明数据契约，帮助 IDE 和静态检查；普通 Python 标注本身不自动拦截错误类型。

**示例：**

```python
def describe(code: str, quantity: int | None = None) -> str:
    return code if quantity is None else f"{code}: {quantity}"
```

`str | None` 表示字符串或空值；`list[dict]` 表示字典列表；`Any` 放宽静态约束。`Callable[[str], Awaitable[Any]]` 表示接收字符串、返回可等待对象的函数，项目 `_safe_query` 使用了这一形式。

### 8.3 TypedDict 与 Pydantic

**作用：**`TypedDict` 描述字典形状，Pydantic 负责运行时输入校验；二者不能互相替代。

**位置：**`AgentState` 与 `api/dto/chat.py`。

**示例：**

```python
class ExampleState(TypedDict, total=False):
    material_code: str
    quantity: int

class FreezeInput(BaseModel):
    quantity: int = Field(gt=0)
```

`total=False` 表示字段可以缺省，不等于每个值都允许 `None`。Pydantic 的 `gt=0` 会验证数量；普通 TypedDict 不会在赋值时执行同类验证。

`Field(validation_alias=..., serialization_alias=...)` 可将外部 `conversationId` 映射到内部 `conversation_id`，保留接口命名兼容。

### 8.4 dataclass 与 Enum

**作用：**dataclass 简化数据容器；Enum 限定可选状态或意图，减少随意拼写。

**示例：**

```python
@dataclass(frozen=True, slots=True)
class Result:
    material_code: str
    available_qty: int

class IntentType(str, Enum):
    QUERY_STOCK = "QUERY_STOCK"
```

`frozen=True` 禁止通常的属性重新赋值，但不会深度冻结属性内部的列表或字典。`slots=True` 限制实例属性布局。`asdict(result)` 将 dataclass 转为字典；它和 Pydantic 的 `model_dump()` 适用于不同对象。

### 8.5 class self 和依赖注入

**作用：**对象保存自己使用的依赖，避免每个方法都重新创建 HTTP Client 或模型。

**示例，教学简化：**

```python
class QueryService:
    def __init__(self, inventory_client):
        self.inventory_client = inventory_client

    async def query_stock(self, code):
        return await self.inventory_client.query_stock(code)
```

`self` 是当前实例；`__init__` 初始化实例。外部传入 Client 就是依赖注入，可以传正式 Client，也可以传测试替身。

### 8.6 Protocol 与接口

**作用：**描述业务需要的方法，不让业务层绑定某个具体 HTTP 实现。可以类比 Java interface，但 Python Protocol 主要采用结构化类型约束。

**位置：**`ports/inventory.py`。

**示例：**

```python
class InventoryPort(Protocol):
    async def query_stock(self, material_code: str) -> StockQueryResult: ...
```

满足同样方法签名的对象可作为实现，不一定必须显式继承该 Protocol。`...` 是省略号对象，在此作为接口方法占位，不表示已经执行查询。

### 8.7 装饰器

**作用：**在函数或类定义处注册或包装行为。

**示例：**

```python
@router.post("/query")
async def query_endpoint():
    return {"ok": True}

@tool
async def query_stock(material_code: str) -> dict:
    """查询指定物料库存。"""
    return await capability.execute(material_code)
```

路由装饰器把函数注册成 HTTP 接口；`@tool` 根据函数名称、说明和参数生成工具对象；`@asynccontextmanager` 包装生命周期函数。它们不是同一种功能，只是使用同一种装饰器语法。

### 8.8 工厂函数与闭包

**作用：**装配阶段传入依赖，返回一个符合 Node 调用形式的函数。内部函数保留对外部依赖的引用。

**位置：**`create_query_stock_node`、`create_intent_recognition_node`、`create_wms_tools`。

**示例，教学简化：**

```python
def make_node(capability):
    async def node(state):
        result = await capability.execute(state["material_code"])
        return {"answer": str(result)}
    return node
```

`make_node(capability)` 返回函数，不是立刻查询；之后图调用返回的 `node(state)` 才执行。可以类比 Java 中捕获外部依赖的 lambda，但遵循 Python 运行规则。

### 8.9 星号参数与字典展开

**作用：**让调用意图明确，或把已有字段组合成新字典。

**示例：**

```python
def start(*, material_code, quantity):
    return {"material_code": material_code, "quantity": quantity}

result = start(material_code="MAT001", quantity=30)
payload = {**result, "status": "WAITING_APPROVAL"}
```

参数列表中的单独 `*` 要求后续按名称传参；`**arguments` 在函数定义中收集关键字参数，在调用中展开关键字参数，在字典中合并字段。字典同名键以后面的值为准，属于浅层合并。

### 8.10 字典读取 空值和格式化

**作用：**安全读取可能缺少的状态字段，构造可读回复。

**示例：**

```python
code = state.get("material_code")
message = state.get("user_message", "")
answer = f"物料 {code}，数量 {quantity}"
```

`state[key]` 缺键抛 `KeyError`；`get(key, default)` 缺键返回默认值，但已有键值为 `None` 时仍返回 `None`。`value or default` 对空串、0、False 也会取默认值，因此数量判断常用 `quantity is None`。

### 8.11 推导式与异步遍历

**作用：**紧凑地构造集合；逐项等待异步数据源。

**示例：**

```python
tool_map = {item.name: item for item in tools}
names = [item.name for item in tools if item.name.startswith("wms_")]

async for snapshot in graph.aget_state_history(config, limit=100):
    print(snapshot.values)
```

`async for` 的下一项可能需要等待数据库，不代表所有历史项并行读取。

### 8.12 海象运算符

**作用：**在表达式内部赋值，避免先读取一次、循环末尾再重复读取。

**位置：**SSE 消费循环。

**示例：**

```python
while (event := await queue.get()) is not None:
    yield encode_sse(event)
```

先把读取结果赋给 `event`，再判断是否为结束哨兵。这里使用 `is not None`，不是简单真假判断，避免把合法的假值当成结束。

### 8.13 try except finally 与取消

**作用：**把业务错误转为可理解结果，并在正常、异常或取消退出时清理资源。

**示例，教学简化：**

```python
try:
    await execute_agent()
except asyncio.CancelledError:
    raise
except Exception:
    logger.exception("执行失败")
finally:
    await publisher.close()
```

当前 Python 中 `CancelledError` 继承 `BaseException`，不能把它当普通业务失败吞掉。`raise ... from exc` 保留异常因果链，便于服务端排查；对外响应仍应避免泄漏凭据和原始正文。

### 8.14 with async with 和超时

**作用：**成对管理资源的进入和退出。同步资源用 `with`，异步资源用 `async with`，具体取决于对象支持的协议。

**示例：**

```python
async with asyncio.timeout(20):
    result = await tool.ainvoke(arguments)

async with pool.connection() as connection:
    async with connection.cursor() as cursor:
        await cursor.execute(sql, parameters)
```

连接块结束会按连接池上下文协议处理提交、回滚和归还。不要据此推断外部 Java 请求也参与同一个数据库事务。

### 8.15 Depends property 和 staticmethod

**作用：**分别解决 HTTP 依赖获取、兼容属性读取和无实例依赖的辅助方法。

**示例：**

```python
async def endpoint(service: AgentService = Depends(get_agent_service)):
    ...

@property
def thread_id(self):
    return self.conversation_id

@staticmethod
def make_config(thread_id):
    return {"configurable": {"thread_id": thread_id}}
```

FastAPI 调用依赖函数取得当前应用服务；property 允许像字段一样读取计算值；staticmethod 不自动接收 `self`。这些机制都不意味着创建新的操作系统线程。

## 9 前端语法和流式展示

### 9.1 ref computed 和模板绑定

**作用：**让数据变化驱动页面刷新，减少手动操作 DOM。

**示例，教学简化：**

```vue
<script setup lang="ts">
import { ref, computed } from 'vue'
const message = ref('')
const canSend = computed(() => message.value.trim().length > 0)
</script>

<template>
  <input v-model="message" />
  <button :disabled="!canSend">发送</button>
</template>
```

脚本中 ref 常通过 `.value` 访问，模板自动解包；`v-model` 双向绑定输入；`:disabled` 绑定属性；`@click` 注册点击处理；`v-for` 渲染列表，稳定的 `:key` 帮助 Vue 识别每项。

### 9.2 TypeScript 类型和回调

**作用：**描述前后端事件契约，让调用处获得静态检查。

**示例：**

```typescript
interface RequestBody { message: string; conversationId: string }
type Handler = (event: AgentEvent) => void
```

`import type` 只导入类型；`Promise<void>` 表示异步完成但无业务返回值；箭头函数常用于事件回调。`JSON.parse(text) as AgentEvent` 是类型断言，不会执行完整运行时字段校验。

### 9.3 fetch Reader 和 SSE 分帧

**作用：**POST 聊天请求并持续读取响应，缓存不完整网络分片。

**位置：**`services/agent.ts`、`utils/sseParser.ts`。

**示例，教学简化：**

```typescript
const reader = response.body!.getReader()
const decoder = new TextDecoder('utf-8')
while (true) {
  const { value, done } = await reader.read()
  if (done) break
  const text = decoder.decode(value, { stream: true })
  parser.push(text).forEach(onEvent)
}
```

正式实现先检查响应状态和 body，并在结束时处理 decoder 尾部内容。`{ value, done }` 是对象解构；`stream: true` 保留跨分片的 UTF-8 解码状态，避免中文字符被网络分割时解码错误。

一个网络 Chunk 可能只有半条事件，也可能有多条事件，因此不能对每个 Chunk 直接 `JSON.parse`。Parser 缓存后按空行切出完整 SSE 帧，再提取 `data:`。

### 9.4 事件流和 Token 流

**作用：**区分“过程实时可见”和“答案逐字生成”。

**示例：**当前可以先发送 `intent_start`，再发送 `tool_start/tool_end`，最后在 `done` 中发送完整 `answer`。

当前分析子 Agent 使用模型 `ainvoke()` 取得一轮完整结果，正式 SSE 路由没有通过 `astream_events()` 转发模型 Token。仓库有 TokenBuffer 和历史 Token 展示相关代码，不代表所有当前回复都已实现逐 Token 流式输出。

## 10 实际请求跟读示例

### 10.1 查询库存

**作用：**用最短业务路径串起所有层次。

**示例：**用户输入“查询 MAT001 库存”。

```text
App.vue
→ services/agent.ts 发 POST /api/agent/chat/stream
→ agent_stream_router 创建 requestId、Publisher、Agent Task
→ AgentService.chat 设置初始状态与 conversationId
→ 主图识别意图、合并上下文、校验参数
→ query_stock Node
→ StockQueryCapability → WmsQueryService
→ WmsInventoryClient → Java GET api/wms/inventory/MAT001
→ 转换库存模型 → 节点组织回答
→ done 事件 → SSE Parser → 页面更新
```

### 10.2 分析库存

**作用：**理解模型自主选择工具的范围与限制。

**示例：**用户输入“分析 MAT001 为什么有库存却不能出库，并看看在哪些库位”。

```text
主图 → InventoryAnalysisNode → InventoryAnalysisSubAgent
→ 模型提出工具调用
→ tool_runner 发布开始事件、执行工具、记录耗时和结果
→ 成功结果加入证据，失败结果不作为库存事实
→ ToolMessage 回传模型 → 下一轮推理
→ 最终回答附查询依据 → 主图返回 → done
```

`INVENTORY_TOOL_SOURCE` 决定本地 Tool 或 MCP Tool；模型不能因此绕过工具白名单访问任意数据库。

### 10.3 发起冻结并审批

**作用：**理解聊天请求结束后，工作流仍可保持待审批状态。

**示例：**用户提出冻结请求，系统生成流程实例 `freeze-X`，接口返回等待审批。随后通过冻结恢复接口提交：

```json
{
  "threadId": "freeze-X",
  "approved": true,
  "approverId": "operator-demo",
  "remark": "教学示例，请勿直接用于真实库存"
}
```

这是请求结构示例，不是执行指令。后端用该流程 ID 找到 Checkpoint，经审批节点、审计节点再进入冻结执行。真实环境必须额外确保审批人身份可信且具有权限。

## 11 测试与当前边界

**作用：**区分代码机制、自动化测试覆盖和真实外部系统验收。

| 范围 | 示例文件或位置 | 主要验证目标 |
|---|---|---|
| 意图与补参 | `test_agent_intent.py`、`test_parameter_validation_node.py` | 输入识别、缺参及参数规则 |
| 图与会话 | `test_checkpoint.py`、`test_agent_state.py` | 状态保存、会话隔离 |
| 冻结工作流 | `test_freeze_inventory_workflow.py` | 审批通过、拒绝与异常路径 |
| 审计和幂等 | `test_approval_audit_idempotency.py` | 重复操作与审计行为 |
| MCP | `test_mcp_inventory.py`、`test_mcp_failures.py` | 工具契约、协议调用与失败处理 |
| HTTP 与生命周期 | `test_api.py`、`test_resource_lifecycle.py` | API、依赖替换、资源释放 |
| 架构 | `test_architecture.py` | 导入边界约束 |
| 前端 | `frontend/src/utils/*.test.ts` | SSE 解析与执行状态投影 |

后端测试文件相对于 `backend/tests/`。测试配置会同时发现 MCP Server 测试。

**示例命令：**

```powershell
# 项目根目录，使用当前项目虚拟环境
.\backend\.venv\Scripts\python.exe -m pytest -q

# 前端目录
cd frontend
npm test
npm run build
```

自动化测试中的模型替身和 WMS Mock 不代表真实 Java、模型、权限与数据库重启恢复验收。修改 Agent/Intent 时还需按 AGENTS.md 执行对应 Evaluation，不能把“有 pytest 文件”等同于完整 DoD 通过。

目前的主要边界是：MCP 仅只读分析试点；前端审批交互尚未闭环；没有完整生产身份链路；没有同实例分布式锁或跨系统事务；库存风险等级和更完整的分析结果契约不能仅因存在设计文档就算已实现。

## 12 常见误解速查

| 误解 | 正确理解 |
|---|---|
| `thread_id` 就是 Python 线程 ID | 它是 LangGraph 图状态标识 |
| 写 `async def` 就自动并行 | 需要 Task 等调度机制，顺序 await 仍是顺序逻辑 |
| `yield` 就是返回后结束 | 它产出并暂停，消费者可继续推进 |
| lifespan 的 yield 每条请求执行一次 | 它划分应用启动、运行、关闭阶段 |
| `interrupt` 必须挂住浏览器连接 | 图状态持久化后可由新请求恢复 |
| local 工具意味着模拟库存 | 当前 local 工具仍调用真实 WMS HTTP API |
| 所有调用已经经过 MCP | 当前普通查询与冻结仍通过 HTTP 适配器 |
| SSE 已经等同逐 Token 输出 | 当前主链路主要推送阶段与工具事件，done 携带答案 |
| Checkpoint 自动解决同会话并发 | 持久化和并发串行化是两个问题 |
| 审批审计成功代表冻结一定成功 | 两个系统之间没有原子事务 |
| TypeScript 的 as 会校验后端 JSON | 它主要影响静态类型，不是运行时验证 |
| 根 README 就是最新实现 | 优先结合后端 README、实际装配和当前测试 |
