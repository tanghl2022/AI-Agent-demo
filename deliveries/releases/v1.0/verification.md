# 1.0 验证
G1 自检通过，复用现有库存契约。G2 隔离环境验证通过。
Java 17 Spring Boot 3.5.15 + H2 MySQL 模式执行 V1.sql，ReleaseTest 核对总量 42、可用 12、库位数量 null 及不存在物料。Python 现有基线 103 通过，Java 和模型用替身的 MCP 测试不代表生产联调。
