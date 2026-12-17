# D-058 意图理解与路由

## 范围

V58 的第一阶段保留混合路由。完整指标查询先于单据匹配，避免把“MAT001 被预占了多少”送入预占明细。今日概览支持“我刚上班，先帮我看看有什么急事”。明确制度、明确单据、经营分析和已有跨单据调查继续走专用流程。

主图复用 IntentResult，新增 DAILY_OVERVIEW、KNOWLEDGE、HOLD_DETAILS、SHIPMENT_OPEN、RECEIPT_OPEN。移除模糊单据单独的模型调用，统一记录 intent_dispatch 耗时。旧分类器独立的 3 秒超时随之移除，语义识别沿用主图模型配置。SSE 轨迹显示中文意图及来源。原文与当前身份限制查询范围，读取客户端仅通过 Runtime 传递。规则与语义预占查询共享会话焦点，追问重新读取授权单据。

## G2 验证

- 仓库根目录运行 backend/.venv/Scripts/python.exe -m pytest backend/tests mcp-server/tests -q，265 项通过，包含适配器集成、MCP、架构及只读边界。
- backend 目录运行 .venv/Scripts/python.exe -m evaluations.run --suite agent，174 项通过，和上面的用例有重叠。
- 同目录运行 .venv/Scripts/python.exe -m evaluations.run --suite intent --live。DeepSeek V4 Flash，规则 12/12，模型 12/12，关键用例 4/4。记录在 backend/evaluations/intent-live.json。单并发，模型分类一次调用，失败率 0%，P50 545 ms，P95 1197 ms（最近秩），规则耗时 0 至 1 ms。仅为本次分类样本，未计业务查询与完整回答。
- npm.cmd --prefix frontend test 通过 38 项，npm.cmd --prefix frontend run build 通过。

## 限制与回退

没有 Java、MCP 契约、数据库或配置变更。未重启本机服务，未做浏览器和真实 WMS 端到端验收。Word 副本正文已核对，环境缺少 LibreOffice，未验证分页。回退时恢复上一版 Agent 和前端即可。

24 条意图样例用于回归，不能代表生产准确率。通用多目标拆解、持久化跨能力记忆和健康快照补齐不在本次范围。
