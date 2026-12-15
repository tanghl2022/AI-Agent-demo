# D-004 库存健康试点

## G2 隔离验收

2026-12-15 全量 pytest 173 通过，离线 Agent 子集 113 通过，规则意图 6/6、回答字段 55/55。模型 8 条未执行，含关键 1 条。前端构建及 Vitest 6 项通过。Java ReleaseTest、真实 MCP HTTP + Java Provider 通过。本机 lab ASGI 测试使用 test_health.QUESTION，SSE 最终回答和站内预警一致。未验收浏览器布局、真实业务数据或生产环境。

## 复跑

同级 wms-service 须先有 Maven 测试生成的 Surefire XML 和对应本地依赖。在项目根目录用 PowerShell 7 运行 ./scripts/start-lab.ps1 -Verify。去掉 -Verify 启动本机演示，需配置模型密钥，浏览 http://127.0.0.1:8010/ 。演示仅使用 backend/evaluations/health-synthetic.json。首页登录后自动读取，每5分钟轮询，关闭页面即停止。健康问句走只读规则路由，无模型计算。普通服务需先启动 MCP，旧 local 设置须改为 mcp。

## 上游数据契约

Java WMS_HEALTH_FILE 指向由可信数据发布方原子替换的 UTF-8 JSON。参照模拟样本，根对象另加 tenant、warehouse、day（服务当地当天 YYYY-MM-DD）。version 每次发布唯一，Java wms.tenant 和 wms.warehouse 必须和 Agent 的 ADVICE_TENANT_ID、ADVICE_WAREHOUSE_ID 一致。一号仓试点编码 WH001，lab/demo 仅演示。生产须配置 JWT、MCP 和 Java 服务令牌。金额仅向获准查看成本的试点用户开放部署，现共用 inventory:read。

每个物料 code 唯一。available 为可用件数，outbound30 为近30天出库件数，outboundCost30 为出库成本（元），stockValueSum30 为30个日末库存金额之和，demand30 为同期未预占需求总件数。lots 为现存批次的库龄天数、数量和单位成本。receipts 为未入账采购余量，同单同到货日合并，day 从明天1起算，confirmed 仅 true 计入。最早缺货按每日消耗后到货前判断，峰值缺口向上取整。发布方须保证完整30天、统一人民币与件数、在途完整，未知不可填零。当前尚无生产快照生成任务。

真实脱敏专项评估待补。需以一致代号替换租户、仓、物料及订单号，保留日期间隔与成本数量关系，独立复核排名、周转、首次缺货日、峰值缺口、有效订单和优先级。禁止将真实数据写入演示样本。
