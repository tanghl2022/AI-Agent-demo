# WMS Agent Engineering Rules

## 架构基线

开始迭代前阅读 [技术架构基线](architecture/BASELINE.md) 和相关 ADR。以 Markdown 为维护源，Word 为同步副本。演进建议不代表已批准变更。优先复用现有界面、能力和工具，说明新组件承担的独立职责。

当前聊天助手只读分析，不得发起、审批或执行 WMS 业务写操作。第 6 节描述高风险写操作的安全约束，不授权启用聊天写功能。Agent 仅可访问自身运行库保存技术状态，业务与知识数据必须经 MCP 和 Java 授权访问。

## 1. 项目目标

本项目用于构建企业级 WMS AI Agent。

核心技术：

- LangGraph
- Tool Calling
- MCP
- Java WMS API
- Agent Evaluation


## 2. 系统调用边界

标准调用链：

User
→ Main Agent
→ SubAgent / Capability
→ Tool Calling
→ MCP Server
→ Java WMS API
→ Database


禁止：

Agent → Database

MCP Server → Database

LLM → Database


## 3. Agent 职责

Agent 负责：

- 理解用户意图
- 信息分析
- 任务规划
- Tool 选择
- Tool 调用
- 结果解释

Agent 不负责：

- 核心业务规则
- 库存事务
- 状态机
- 权限最终判定
- 数据一致性


## 4. WMS Java Service 职责

确定性业务规则必须由 Java WMS Service 实现。

包括：

- 库存计算
- 库存预占
- 库存冻结
- 移库
- 出库确认
- 状态机
- 幂等
- 事务
- 权限校验


## 5. MCP 规则

MCP 是 AI 与 WMS 之间的能力适配层。

MCP：

可以：

- 定义 Tool
- 参数转换
- 调用 Java API
- 返回标准结果

禁止：

- 直接操作数据库
- 实现核心库存业务逻辑
- 绕过 WMS API


## 6. 写操作

所有高风险写操作必须：

Agent
→ Proposal
→ Human Approval
→ MCP
→ Java WMS API

禁止 Agent 自动执行：

- 库存扣减
- 库存调整
- 冻结
- 解冻
- 移库确认
- 出库确认
- 设备控制


## 7. 开发流程

任何非简单修改必须遵循：

DEFINE
→ DESIGN
→ G1
→ IMPLEMENT
→ VERIFY
→ G2


## 8. Implement 规则

Codex 实现代码时必须：

1. 阅读 behaviors.md
2. 阅读 decisions.md
3. 阅读 contracts.md
4. 阅读 tasks.md
5. 不得自行改变已经确认的 Behavior
6. 不得自行改变 Architecture Decision
7. 超出 Scope 时停止并报告


## 9. Test

修改业务代码必须增加 Unit Test。

修改 MCP Tool 必须增加 Contract Test。

修改 Agent：

必须运行 Agent Evaluation。

修改 Intent：

必须运行 Intent Evaluation。


## 10. Definition of Done

任务只有同时满足以下条件才算完成：

- Unit Test PASS
- Integration Test PASS
- MCP Contract Test PASS
- Agent Evaluation PASS
- Critical Evaluation Cases PASS
- Architecture Rule PASS
- 无未确认 Scope Change

## 11. 代码组织与设计原则

开发前先看 [Agent 源码导航](backend/wms_agent/README.md) 和同类功能的现有实现。提交时说明职责归属、依赖方向和回归验证。

1. 单一职责。按变更原因划分文件。HTTP 层处理请求和响应，应用层编排用例，适配器处理协议，持久化层处理技术存取。禁止把检索、鉴权、报表和工具执行塞进同一个控制器。前端页面负责组合，查询、格式化和可复用展示分别测试。
2. 开闭原则。新增同类能力优先扩展现有策略和显式注册表。新增复合任务要同步契约、候选范围、处理器和测试。调度器负责执行约束，不按工具名称堆叠分支。未注册能力拒绝执行。
3. 依赖倒置与接口隔离。应用按需要声明小接口或可调用对象，组合根负责注入具体实现。不得把 SDK、数据库连接或整个应用容器传给只需单个读取器的业务节点。
4. 里氏替换。替换实现须遵守同一输入、返回、异常、取消和授权语义。演练只在明确启用时使用，注明来源，禁止用演练数据填补线上失败。
5. 工厂与组合。多实现选择、按请求绑定身份或复杂资源装配时，使用具名工厂。共享配置和客户端生命周期归组合根。单一无状态函数直接复用，避免空接口、无意义基类和层层转发。全局注册表不得缓存用户、会话或请求结果。
6. 目录归属。wms_agent 根目录仅放包初始化、配置、启动入口和装配。优先复用既有领域包。不得引入同义平行目录或以 utils、common、manager 收纳无关逻辑。MCP 客户端在 integrations/mcp，工具定义和 Java 协议适配在各自 Server 工程。
7. 迁移与验证。移动模块须同步更新动态导入、命令入口、测试、评测和导航。保留对外契约，架构检查失败先修依赖方向，不得放宽检查规避失败。提交前运行 test_architecture.py 和 test_structure63.py 及本文件规定的其他测试。
