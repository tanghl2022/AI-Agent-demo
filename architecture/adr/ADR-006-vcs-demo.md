# ADR-006 独立 VCS 设备演练

2026-12-17 · 已确认范围为独立 VCS MCP 与 Java 硬件模拟，供本机问答。

VCS 的工具和 Java 客户端放在 vcs-mcp-server。模拟数据源位于 wms-service/vcs-simulator 独立 Maven 模块。它不参与原 WMS 主包构建，仅监听本机。两段调用各用独立临时凭证，VCS 不接收 WMS 会话。网页仍经 WMS 登录和 inventory:read 检查。命令行仅提供隔离的演练问答。

设备读失败时报告不可用。模拟结果标记 VCS-DEMO，禁止替代真实业务或参与真实订单归因。现有 Agent 与 WMS MCP 不依赖模拟器启动。关闭演练配置并停用演练进程即可回退。接入真实设备前需另行确认授权、采集有效期和关联证据，不允许通过本次变更启用控制命令。
