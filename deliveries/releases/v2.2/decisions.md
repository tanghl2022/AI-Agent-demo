# 2.2 decisions

G1 设计自检：沿用 ADR 分层。模型仅只读，业务事务和最终业务权限由 Java 负责。请求 Trace 跨模型、MCP 与 HTTP；脱敏计数、时延、配置计价和运行统计。
