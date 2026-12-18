# Agent 与意图评测

在 backend 目录运行。仅 --live 请求配置的 LLM（会产生调用费用），使用 intent.jsonl 中的合成问题，不执行任何真实库存操作。离线模式对未命中规则的模型样本明确标记 skipped。

~~~powershell
..\.venv\Scripts\python.exe -m evaluations.run
..\.venv\Scripts\python.exe -m evaluations.run --suite agent
..\.venv\Scripts\python.exe -m evaluations.run --suite intent --live
~~~

--suite all 为默认值。报告写到本目录的 <suite>-live.json 或 <suite>-offline.json，重复运行覆盖同名报告。意图指标要求分类、当前轮物料和数量同时匹配。critical 是子集。agent_exit 为独立 pytest 回归子进程退出码，覆盖真实 LangGraph、临时 MCP HTTP、模型和 WMS 替身、错误隔离及架构测试。该子集和全量 pytest 存在重叠。任一失败或模型错误使命令返回非零。离线通过不能代表真实模型效果。

## 操作验证

查询 MAT001 库存、查MAT001库位等明确指令走完整匹配规则。其他表达走结构化模型，intent_result.source 为 rule 或 model。冻结补参时输入“算了，不用了”会清空本轮物料和数量；切换为“查MAT002库存”只查询新物料。取消不撤销待审或已提交的业务工作流。

INVENTORY_TOOL_SOURCE=mcp 时固定库存和库位查询与分析共享 MCP 只读工具，不自动回退 HTTP。local 保留开发兼容。库存无记录返回 NOT_FOUND，响应结构异常为 INVALID_RESPONSE，超时为 UPSTREAM_TIMEOUT，不可用为 UPSTREAM_UNAVAILABLE。普通聊天返回 errorCode，流式请求在 done.data.errorCode 中返回。只有带明确业务标识或匹配当前物料的旧版错误才被判定无记录。

## V2.0 单独检查回答相关性

在 backend 目录执行 `..\.venv\Scripts\python.exe -m evaluations.run --suite answer`。从 answer.jsonl 读取预期字段，运行精确规则、上下文合并和库存查询节点；只替换上游库存，不调用模型。报告 answer-offline.json 逐条记录可见回答、字段精确率、召回率和 F1。grounded 核对物料与每项数量，passed 还要求顺序、字段和预期一致。宏平均 F1 不代表开放问题的语义质量。

`--suite intent --live` 用合成输入独立检查模型回退和标注的 query_focus。`--suite agent` 额外覆盖多轮、错误隔离与 SSE。`--suite all` 包含三组。显示层无单位来源时不追加“件”。

在 backend 目录执行 python -m evaluations.generalization124 检查固定检索改写题。加 --live 使用已配置的真实规划模型和隔离业务读取器，会产生模型费用。五组合成场景验证目标拆解、查证、停止和冲突。离线图回归见 tests/test_v124.py。
