# V76 至 V80 交付记录

## 变更范围

|版本|实现入口|行为与限制|
|---|---|---|
|V76|agent/capabilities/semantic.py|使用现有规划模型按本轮可用标签选择能力。仅展示本地可信标签，按依赖、实体和已绑定工具收窄范围。小目录直接选择，未引入向量索引、额外召回模型或远端工具描述。|
|V77|agent/nodes/agent/intent_recognition.py、planning/planner.py|新口语组合先提取 2 至 6 个原文目标，再逐项绑定不同能力。计划漏项、目标重叠、顺序异常、无法绑定时澄清。已有明确指令和专用组合保留原路径。|
|V78|agent/planning/conditional.py、graph.py|普通查询可先读运营概览，再按照授权信号在用户提出的后续任务内复核一次。支持今日缺货、超期预占、未完成入库、今日盘点差异四种正向条件。无证据、失败、拒绝、预算耗尽或未知任务均停止，保留已取结果。设备诊断沿用独立流程。|
|V79|agent/state/reference.py|支持物料代词和一次补码。上下文按授权会话隔离，过期或无物料则追问，下一轮独立 MAT 编码只恢复白名单视图，仍走正常授权读取。|
|V80|backend/tests/test_v80.py、backend/evaluations|新增 360 个组合回归。条件句保留前后目标，避免模型把谓词当成任务。后置物料码不会过滤前面的全仓收发查询。|

沿用 Main Agent、LangGraph、MCP、Java 与现有 UI。没有数据库变更、业务写入、新工具协议或前端接口变更。启动时重新加载 Agent，前端无需新增配置。

## 验收问句

- “今天哪些货没发走，哪些还没收进来，MAT001 还能用多少？”应查两类未完成订单与物料库存，MAT001 仅用于最后一项。
- “今天仓库运行怎么样，如果有今日缺货，再查未完成的出库订单”应先读概览。没有满足条件的证据时明确说明未补查，不能推断全部正常。
- 新会话问“它的库存流水呢？”应先确认物料。补充编码后只查当前仓对应记录。取消或切换会话后不延续旧目标。

## 验证方式

在根目录使用 backend 虚拟环境。离线模型跳过与在线结果分别记录，Agent 子集与全量测试重合。前端在 frontend 运行 npm test 和 npm run build。没有使用真实业务账号进行线上仓库或设备联调。

- [离线评测](../../backend/evaluations/all-offline.json) 对应 backend 下 python -m evaluations.run --suite all。
- [在线意图](../../backend/evaluations/intent-live.json) 对应 python -m evaluations.run --suite intent --live。
- [在线规划](../../backend/evaluations/planning-live.json) 对应 python -m evaluations.planning。固定合成问句、配置模型与隔离读取器。前三条从规划入口开始，后三条包含分类。reads 仅统计单据读取，模型用量按阶段记录。
- 360 个变体由 200 个快捷路径、100 个范围限制、60 个条件解析组成。它们不能代替真实用户盲测。早期复测发现模型可能少填物料、误拆条件。现从原文绑定唯一物料，明确条件直接提取两段，再由模型选择能力。

## G2 最终结果

以下命令退出码均为 0。

|验证|结果|
|---|---|
|python -m pytest -q|850 通过，包含聊天集成、WMS 和 VCS MCP 契约|
|python -m pytest -q backend/tests/test_architecture.py backend/tests/test_structure63.py|5 通过|
|evaluations.run --suite all|Agent 742 通过，答案 55/55，规则 30/30，离线跳过模型 22 条（含关键 6 条）|
|evaluations.run --suite intent --live|deepseek-v4-flash 规则 30/30，模型 22/22，关键 15/15，失败、错误、跳过均为 0|
|evaluations.planning|6/6。收发与库存三目标 2 次调用、1955 Token。条件未触发 1 次调用、561 Token|
|npm test、npm run build|56 通过，构建成功|

中途复测出现过发货受阻与库存分析混淆、数量和位置目标被填入通用字段的情况。调整专用分类边界和结构化字段说明后全量复测通过。在线结果只代表本轮采样，不能保证模型每次返回相同结果。
