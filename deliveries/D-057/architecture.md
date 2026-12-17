# WMS AI Agent 技术架构确认稿

2026-12-17 · 当前运行结构

```mermaid
flowchart TB
  UI["Vue 3 + TypeScript + Vite · 5173"]
  A["Python FastAPI · 8000"]
  C["仓储分析能力与受限路由"]
  G["LangGraph 主图与工具选择"]
  M["FastMCP · HTTP · 8001"]
  J["Java 17 + Spring Boot · 8080"]
  UI -->|人工操作 /api/system| J
  UI -->|问答与分析 /api/agent| A
  A -->|SSE| UI
  A --> C
  A --> G
  C --> M
  G --> M
  M -->|REST| J
  J --> W[(std_wms_ai)]
  J --> K[(wms_knowledge + pgvector)]
  A -->|检查点和审计| S[(wms_agent)]
  A --> L[DeepSeek]
  A --> E[线上 Embedding 或本机 Ollama]
```

三个逻辑库位于 PostgreSQL。MCP 不直连业务库，Java 负责最终授权和事务。模型不直接获得连接或库存写工具。知识维护经受控接口执行，与聊天工具隔离。Java 校验知识版本和可见范围，执行 BM25、向量检索与 RRF。线上向量回填限手动确认的已发布启用内容，精排未启用。部分旧分析仍使用本地索引。

## 待确认的目标

保留四个运行进程。将散落的业务分流逐步统一到主图，简单请求走确定性节点，复杂请求执行有上限的只读计划。统一证据、缺失说明和调用耗时。由 Java 管理每日快照的来源校验、补齐和发布。后台任务仅负责经授权的文档解析和索引，线上外发范围不自动扩大。每个节点按租户、仓库、角色和用户隔离。

## 本轮验收

今日概览优先使用授权单据，不依赖物料编码或过期健康快照。入库页面复用库存作业的 lines、ledger、post，人工确认数量、料箱、分格和批次。无数据库迁移。通过 248 项后端测试、151 项 Agent 评测、37 项前端测试及构建。原句实测 242 ms。入库验证读取订单 10001 和台账，没有提交实际库存变动。未做浏览器点击验收。
