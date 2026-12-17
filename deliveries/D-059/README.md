# V59 · 按物料查询仓库记录

本轮扩充一个只读工具 wms_inventory_records。工具定义、Java HTTP 客户端和契约测试分别在 mcp-server/wms_mcp/tools/records.py、mcp-server/wms_mcp/clients/records.py 和 mcp-server/tests/test_records.py。server.py 负责注册。Agent 侧只承担意图解析、调用及展示。沿用 V58 架构和授权边界。

| kind | 示例 | 数据范围 |
|---|---|---|
| boxstock | 查看 MAT001 料箱分格明细 | 料箱、分格、库位、批次、数量 |
| lotstock | MAT001 的批次库存有哪些？ | 批次、数量、料箱数 |
| movements | 查询 MAT001 库存流水第2页 | 过账时间、单号、作业、批次、料箱、分格、作业数量、期初、期末、作业号 |
| freezes | MAT001 冻结申请记录 | 申请时间、编号、数量、状态。申请人仅看自己的记录，审批人依 Java 授权查看。不能推断当前冻结余额。 |

示例中的物料编码需替换为可访问的实际编码。每页最多 20 条。more 表示是否还有下一页。无记录、权限拒绝和数据不可用分别反馈。工具不返回备注、经办人或审批人。明确请求走规则和 LangGraph 只读节点，不开放模型任意选择 Java 路径或跨仓身份。

## 发布与验证

先更新 Java 服务至 633f579 或后续兼容版本，再更新 MCP、Agent 和前端。两个服务凭证均配置时注册新工具。Java 使用 InventoryGuard、当前会话、inventory:read 和已有视图菜单校验。无需数据库脚本或新增授权。回退时先回退前端、Agent 和 MCP，旧 Java 页面接口兼容。

- Java 离线 Maven test 共 14 项，10 项通过、4 项条件跳过。H2 隔离验证相似物料、跨仓过滤及权限。
- backend/tests 与 mcp-server/tests 合计 280 项通过，含架构、MCP 契约和真实 Streamable HTTP 传输，Java HTTP 边界使用隔离响应。
- evaluations.run --suite agent 通过 183 项，与回归测试有重叠。
- evaluations.run --suite intent --live 通过 28 项，含关键 5 项。规则 16 项，模型 12 项。模型分类单并发 P50 577.5 ms，P95 1591 ms，失败率 0%。新查询每页调用一次 MCP，分类不需要模型。
- 前端 39 项通过，生产构建通过。没有部署或进行浏览器及真实 PostgreSQL 全链路验收。未引入通用自主工具规划。
