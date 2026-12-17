# V66 能力注册与自动发现

管理入口为系统管理 → 模型配置 → MCP 能力目录，需要 admin:ai。启动时读取 WMS 及已启用的 VCS 工具列表，进程内缓存元数据。默认每 300 秒刷新一次，MCP_DISCOVERY_INTERVAL_SECONDS 可调整。管理页刷新会立即重新读取，不触发模型。单个服务故障只撤销该来源的动态候选，不把未知状态当成不存在。

## 如何扩展

1. 在独立 MCP Server 注册 Tool，提供说明、参数 Schema、只读注解与 Java 契约测试。服务发布后会自动出现在目录，按服务名和工具名区分。未知工具标为未审批，无模型调用权限。
2. integrations/mcp/registry.py 配置本地 Policy。复用相同 binding 的工具不需要修改主流程。不同输入或返回契约须先在 integrations/mcp/bindings.py 和 agent/capabilities/catalog.py 注册相应适配器并补测试。策略变更需重启 Agent。
3. 复合入口按原文和可信会话限定候选。模型只收到已批准的标签及本轮可选键。工具描述仅在管理端展示。执行前复核快照、权限和输入契约，沿用 Executor、处理器工厂、事件、超时和 Java 授权。
4. 首个扩展为 wms_inventory_records，验证问句“查 MAT001 库存流水，同时查库位”。用已授权的物料编码测试。单项和跨域工作流保留原入口。V66 没有开放全量工具直接执行，也未替换所有意图规则。

## G2

Python 3.13.9。以下命令退出码均为 0，测试集有重叠。

- 根目录 pytest -q 358 项通过，含双 MCP、HTTP 协议、目录刷新、管理元数据、同名隔离、参数漂移、会话失效、工具下线与异常返回。单独架构与结构检查 5 项通过。
- backend 下 python -m evaluations.run --suite all，Agent 250 项通过，回答 55/55。离线规则 28 项，跳过模型 19 项，其中关键 3 项。
- python -m evaluations.run --suite intent --live 单独在线 47/47，关键 10/10。python -m evaluations.planning 使用在线模型与隔离读取器，3/3。首次流水用例漏选，改为动态枚举后复测一次规划命中流水与库位，513 ms、488 Token。无真实仓库首答和负载数据。
- frontend 下 npm test 53 项通过，npm run build 成功。报告见 backend/evaluations 下 all-offline.json、intent-live.json、planning-live.json。
- MCP 集成使用真实 Streamable HTTP 和隔离 Java 返回。在线模型只使用固定样本。未以真实用户进行生产业务问答。无新增数据库脚本。

## 本地演练发布

本地旧版 WMS MCP 缺少库存记录，重启后通过 list_tools 核实 WMS 13 项、VCS 3 项，记录 Schema 匹配。Agent 与 VCS 演练进程已重启，未登录的健康检查返回身份无效，启动日志显示初始化完成。实际登录后的菜单按 Java 授权决定。

8080 原包缺少 /api/wms/records/{code}。从 Java 仓库 8f385b3 导出已提交源码，在隔离目录使用 JDK 17 和 IDEA 内置 Maven 离线 package，显式加载 Mockito 代理，退出码 0。测试 10 项通过、4 项条件跳过，含库存记录授权测试通过。旧 Maven 3.6.1 不满足编译器插件要求，沙箱默认 Mockito 动态加载受阻。已核实新包包含接口，8080 启动完成。原包备份在 deliveries/pg-full/local/wms-service.pre66.jar，仅本地保留。无 Java 源码变更。
