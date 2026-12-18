# V86 至 V90 交付

## 调用边界和行为

|版本|实现|限制|
|---|---|---|
|86|复合快捷计划与语义计划在 LangGraph 执行前统一校验 ExecutionPlan，检查目录、重复任务、延后任务和状态作用域。|原有单项快捷路径和独立诊断工作流保留。|
|87|口语分类同时产出目标片段、能力键和未完成筛选建议。草案与当前实际能力校验通过后直接执行。|无草案时保留兼容规划，证据复核可另计模型调用。|
|88|全仓收发查询按所属子句绑定物料。还没有完成映射为 UNFINISHED。验证返回行状态，冲突时拒绝标记成功。|只支持已有单据状态与范围，复杂指代仍有限制。|
|89|新增只读 wms_overview，按输入顺序批量转发至 Java 的 GET /api/wms/documents/{kind}，每项传递同一请求身份。本轮同类同参数查询去重。|最多 8 项，MCP_OVERVIEW_PARALLEL 默认 4。部分失败保留其他项，不用模拟值替代。Java 仍逐项授权和读取。|
|90|执行卡片展示 MCP 调用名称、耗时和结果，沿用现有目标和 Token 监控。|调用名称来自运行记录，不展示参数和凭证。|

## 性能与验收

四目标复现使用“今天仓库整体运行情况怎么样？帮我查一下 MAT001 目前还有多少库存、多少可用、存放在哪些库位，同时看看今天有哪些出库订单还没有完成。” 在有调拨权限的隔离读取器测试中，原先 8 个概览请求合并为 1 个，库存、库位、未完成出库各 1 次，合计由 11 降为 4。未完成查询仅带当日和 UNFINISHED，不带 MAT001。相同条件的当日出库明细复用已有概览结果。未测真实生产延迟、吞吐或数据库负载。

比对 V85 与本次 python -m evaluations.planning 的同一组固定问句。口语收发 2 次调用 1868 Token 降至 1 次 1531 Token，收发加库存由 2 次 2039 Token 降至 1 次 1609 Token。模型输出会波动，结果仅为单次记录。[在线规划](../../backend/evaluations/planning-live.json) 使用真实模型和隔离读取器。

## 发布与回滚

先发布 WMS MCP 服务，再更新 Agent 和前端，VCS 演练配对启动方式不变。旧 MCP 不包含新工具，混用会导致概览不可用。无 Java 或数据库改动。回滚先恢复 Agent 和前端，再恢复 WMS MCP。


## G2 验证记录

以下命令退出码均为 0。根目录使用 backend 虚拟环境执行 python -m pytest -q，875 项通过，含集成和 MCP 合约。单跑 test_architecture.py、test_structure63.py 共 5 项通过。frontend 执行 npm test 59 项通过，npm run build 成功。

backend 运行 python -m evaluations.run --suite all，[离线报告](../../backend/evaluations/all-offline.json) 中 Agent 子集 761 项通过，答案 55/55，离线跳过 21 个模型样本，含关键 5 个。另跑 python -m evaluations.run --suite intent --live，[在线意图](../../backend/evaluations/intent-live.json) 规则 34/34、模型 21/21、关键 18/18，无失败或跳过。在线规划 6/6。
