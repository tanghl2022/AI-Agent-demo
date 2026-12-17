# WMS Agent Architecture

当前架构及迭代边界见 [技术架构基线](BASELINE.md)。下文保留早期设计，数据库访问禁令针对直连业务库与知识库。Agent 自身检查点和技术审计使用独立运行库。

## Overall Architecture

User
↓
Web / SSE
↓
Main Agent
↓
Intent Router
↓
Node
↓
Capability / SubAgent
↓
Tool Calling
↓
MCP Server
↓
Java WMS API
↓
MySQL / Redis / MQ


## Layer Responsibility

### Graph

负责流程编排和状态流转。

### Node

负责 LangGraph 执行节点。

### Capability

封装稳定业务能力边界。

### SubAgent

负责需要 LLM 推理、多 Tool 协作的复杂任务。

### MCP Server

负责将 WMS API 暴露为标准 AI Tool。

### Java WMS

负责所有确定性业务规则和数据一致性。


## Dependency Rule

允许：

Graph → Node

Node → Capability

SubAgent → Tool

Tool → MCP

MCP → WMS API


禁止：

Agent → Database

MCP → Database

LLM → Core Business Rule
