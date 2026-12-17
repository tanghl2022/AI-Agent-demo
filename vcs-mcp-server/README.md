# VCS MCP Server

独立的本机只读演练服务。运行方式见 [D-060](../deliveries/D-060/README.md)。仅依赖 Java 模拟器的固定 GET 接口。与 WMS MCP 隔离，不能连接设备、提交任务或执行控制。

| 工具 | 参数 | Java 路径 |
|---|---|---|
| vcs_device_overview | 无 | /api/vcs/devices |
| vcs_device_status | device_id，如 ST02 | /api/vcs/devices/ST02 |
| vcs_active_alarms | 无 | /api/vcs/alarms |

使用 python -m vcs_mcp.server 在本目录启动。VCS_MCP_TOKEN 与 VCS_SIM_TOKEN 分别保护 MCP 和 Java，两份不同的 64 位十六进制随机凭证由启动脚本注入。默认绑定 127.0.0.1，VCS_MCP_PORT 为 8002，VCS_SIM_PORT 为 8082。服务只接受带 simulation=true、warehouse=VCS-DEMO 且满足设备契约的响应。
