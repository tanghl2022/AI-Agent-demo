# V63 · Agent 目录与职责治理

[源码导航](../../backend/wms_agent/README.md) 与 [开发原则](../../AGENTS.md) 共同说明扩展入口。沿用原有服务、语言、权限和数据边界，未引入框架或新数据库表。

| 旧位置（相对 backend/wms_agent） | 当前归属 |
|---|---|
| activity.py、telemetry.py | observability/ 采集与汇总，infrastructure/monitoring/repository.py 持久化 |
| identity.py | security/ 会话和身份，integrations/mcp/access.py 访问授权服务，api/monitoring.py 处理监控查询 |
| knowledge.py、rag.py、semantic.py、splitting.py、local_retrieval.py | apps/knowledge/，其中 knowledge.py 改名为 index.py |
| rag.py 中的 wms_knowledge 调用 | integrations/mcp/knowledge.py，由 bootstrap.py 注入 |
| apps/warehouse/agent/planning.py | 同名 planning/ 包，按契约、候选筛选、规划、处理器、并发、核验合成和图装配拆分 |
| apps/warehouse/api/agent_stream_router.py | 保留 SSE，模型、知识、查询分别由同目录专用路由承接 |
| lab.py、dev_context.py | development/，保留原 lab 命令入口 |

## 兼容与发布

HTTP、SSE、MCP、SQL 和启动命令不变。仓库内测试、评测、联调脚本随 Python 导入迁移。仓库外如直接导入旧的内部模块，需要按上表调整。更新整个 Agent 包后重启进程，保留原来的 VCS 演练开关。回退时恢复旧版本的完整包再重启，无数据回退步骤。

## 验证

- 后端全量 pytest 326 项通过，包含架构检查、契约测试、注册表完整性和路由可达性。
- Agent 离线评测 218 项通过，与全量回归有重叠。在线意图评测规则 25 项、模型 12 项、关键用例 7 项全部通过。
- 前端构建与 49 项测试通过。
- 本机 sim37 / WH001 独立演练会话通过知识库列表读取和复合只读问答。监控从 PostgreSQL 查询到 WMS 8 次、VCS 1 次，均未失败。设备影响判断保留证据不足，复合结果 PARTIAL。
