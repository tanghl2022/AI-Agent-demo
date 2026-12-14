# G2 · 2026-12-14

T1–T9 本轮回归通过。pytest 138，通过的 Agent 子集 80（含架构、关键案例及 MCP 契约）。test_stock_focus.py 验证补参、切换、取消、错误数字与物料负例，并经 ASGI → LangGraph → MCP HTTP → 模拟 Java 校验双指标只查询一次且 SSE 最终回答符合预期。

[离线字段报告](../../backend/evaluations/answer-offline.json) 55/55，宏 F1 1.0，覆盖 3 种库存快照。截图问题依次返回冻结 10、预占 20、可用库存 100。固定数据不能代表真实业务分布。

[意图报告](../../backend/evaluations/intent-live.json) 规则 6/6、deepseek-v4-flash 8/8，含关键子集 4/4。未部署或重启用户进程。本轮不含开放式语义裁判、版本比较和前端新增面板。
