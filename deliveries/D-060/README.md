# V60 · VCS 设备问答演练

## 直接问答

在 wms-agent-demo 根目录运行以下 PowerShell 命令。需要项目现有 Python 虚拟环境、JDK 17，以及同级 wms-service 仓库的 8f385b3 或更新版本。Windows 下如需指定 JDK，可以将 VCS_JAVA 设置为 java.exe 完整路径。

```powershell
.\backend\.venv\Scripts\python.exe .\scripts\vcs-demo.py
```

脚本用临时端口和随机凭证拉起 Java 模拟器和 VCS MCP，调用和聊天共用的设备查询及答复逻辑。输入 exit 或退出结束并回收两个子进程。此模式不调用大模型、数据库或 WMS 服务，不需要登录生产账号。也可直接批量测试。

```powershell
.\backend\.venv\Scripts\python.exe .\scripts\vcs-demo.py "设备概览" "ST02 有什么故障？" "哪些设备有告警？" "AGV02 在线吗？"
```

| 试问 | 固定演练场景 |
|---|---|
| ST01 正在执行什么任务？ | 堆垛机运行中，任务 SIM-101 |
| ST02 有什么故障？ | 堆垛机定位异常 E201 |
| CV01 的状态 | 输送线出口阻塞 E301 |
| AGV01 在哪？ | 空闲，位置 P02 |
| AGV02 在线吗？ | 离线，隐藏过期任务和位置 |
| 重启 ST02 | 只读提示，不发送指令 |

状态为固定示例，采集时间按请求模拟。超过 60 秒、时间在未来或离线时不报告当前位置和任务。没有历史轨迹、不做真实订单延误归因。通用“仓库运行情况”保持原有 WMS 路径。

## 网页入口

已有本机 PostgreSQL、启动凭证和 Java WMS 包的环境，在所需端口未占用时用 PowerShell 7.4 或更高版本运行：

```powershell
.\scripts\start-postgres.ps1 -VcsDemo
```

如 WMS Java 和 WMS MCP 已在运行，且 Agent 和前端已退出，可只启动所需服务：

```powershell
.\scripts\start-postgres.ps1 -VcsDemo -Services agent,web
```

脚本启动 8082 模拟器、8002 VCS MCP，让本次 Agent 和网页使用相同演练开关。登录有 inventory:read 权限的账号，在常用问题或助手中提问。按启动脚本输出记录进程 PID。结束网页演练时仅停止本次启动的进程，常规启动不加 -VcsDemo。脚本不会替换已占用端口上的服务。演练无需 SQL 脚本。

## G2 验证

- 实际运行 Python → Streamable HTTP → VCS MCP → Java 独立进程，核对概览、单台、告警、离线、未知编号与拒绝重启。该路径使用模拟硬件，不连接 PLC。
- Java 子模块 Maven test 通过，覆盖 HTTP 鉴权、GET 限制及未知路径。
- 根目录 python -m pytest 共 307 项通过。Agent 评测 205 项通过，含重叠用例。前端 40 项通过，开启演练的生产构建通过。
- DeepSeek 在线意图评测共 32 项通过，含 6 项关键样例。20 项规则，12 项模型，模型单并发 P50 548 ms，P95 1046 ms，失败率 0%。设备问答使用确定性路由，每次有效查询只调用一个设备工具。
- 未重启原有服务，网页启动脚本已做 PowerShell 语法检查，未做实际浏览器验收。Word 副本已校验正文，环境缺少 LibreOffice，未核对分页。
