# 学习地图

从 [WMS Agent 代码结构与基础语法指南](06-code-structure-and-python-guide.md) 开始。按“作用 → 代码位置 → 示例”介绍当前目录、核心技术、业务设计、协程与会话、`yield` 和前后端语法。

建议依次阅读以下文件，路径相对于 `backend/wms_agent/`：

1. `run.py`、`application.py`：启动入口和 FastAPI 应用。
2. `bootstrap.py`、`infrastructure/container.py`：依赖装配和资源生命周期。
3. `apps/warehouse/api/agent_stream_router.py`：SSE 请求、队列、取消清理。
4. `apps/warehouse/agent/service.py`：会话输入与 Checkpoint。
5. `apps/warehouse/agent/graph/builder.py`、`state/agent_state.py`（位于同一 `agent/` 下）：图节点与状态。
6. `apps/warehouse/agent/nodes/query/query_stock.py`：固定查询链路。
7. `apps/warehouse/subagents/inventory_analysis/agent.py`：Tool Calling 与证据。
8. `integrations/mcp/client.py`：MCP 发现和调用。
9. `apps/warehouse/workflows/freeze_inventory/graph.py`：人工审批、审计和执行。
10. `frontend/src/services/agent.ts`、`frontend/src/utils/sseParser.ts`（相对于仓库根目录）：浏览器消费事件。

当前正式运行时使用 PostgreSQL Checkpoint，SSE 通过 Publisher 主动发布事件。其余早期学习文章中的内存 Checkpoint、Runtime Token 事件和旧路径，应结合当前代码阅读，不能作为现状依据。
