# V81 至 V85 首轮交付

## 实现范围

- V81 单物料数量与位置分别建模。明确双目标优先使用原文解析，模型即使只给出一个库存或位置意图，仍保留有独立原文支持的多项目标。沿用现有单项和跨域流程。
- V82 物料证据契约区分库存汇总和库位。库存读取核验原物料及 Java 返回的四项数量。库位数量不能代替库存。
- V83 复合执行摘要按本轮成功结果核验。库存失败而库位成功显示 1/2。其他能力当前按任务级成功状态标注，不能证明用户未表达或未提取的目标已经满足。
- V84 LangGraph 在普通收集后核对缺口，仅对已绑定的物料双目标补一次未执行的读取。沿用统一处理器、权限和原文物料绑定，不重复失败调用，不从任意结果提取新实体。
- V85 复用意图事件和执行卡片。无目标时兼容旧完成事件，显示能力标识、核验状态及补查标志。旧界面仍可读文本。无 SQL 或 Java 接口变化。

## G2

本轮命令退出码均为 0。根目录后端虚拟环境运行 python -m pytest -q，863 项通过，包含两组 MCP、聊天集成和架构测试。单跑 test_architecture.py、test_structure63.py 共 5 项通过。frontend 运行 npm test 58 项通过，npm run build 成功。

backend 运行 python -m evaluations.run --suite all，Agent 子集 755 项、答案 55 项通过，离线跳过 21 个模型样本（含 5 个关键项）。另跑 --suite intent --live，规则 34/34、模型 21/21、关键 18/18，无失败或跳过。python -m evaluations.planning 6/6。见[离线](../../backend/evaluations/all-offline.json)、[意图](../../backend/evaluations/intent-live.json)与[规划](../../backend/evaluations/planning-live.json)。

截图问句“MAT001 我手头还有几件，去哪儿取？”与五种变体通过聊天入口隔离测试，库存和库位分别调用一次。缺少需求量的够用问题先澄清。测试使用隔离读取器，未联调真实仓库，未做独立大样本盲测。部署需更新前端并重启 Agent。
