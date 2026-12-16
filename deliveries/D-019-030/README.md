# V19 至 V30 试点操作手册

## 启动与数据

现有 V18 测试环境先备份，在 wms-service 的 src/main/resources/db/release 下依次执行 V19_ai.sql 和 V24_business.sql。旧 V25.sql 属于历史版本，与本轮无关。现有数据库不要执行 fresh 或 synthetic 脚本。依次更新 Java、MCP、后端和前端。未切换后端时旧进程仍使用原菜单和接口。

- 演示启动用项目根目录的 .\scripts\start-lab.ps1，打开 http://127.0.0.1:8010/ 。仅监听回环，默认 reader。演示数据保存在 H2 内存库，重启清空。
- 演示租户 sandbox 中，admin / Demo-Admin-2026 可发起申请，checker / Demo-Check-2026 可独立审批。这两个账号仅在演示夹具创建。
- 隔离 MySQL 试验需要已启动的 Docker 引擎和专用 LAB_DB_PASSWORD 环境变量。运行 .\scripts\check-mysql-lab.ps1。仅在独立卷首次初始化导入 synthetic 30 天样本，绑定 127.0.0.1:13316，重启独立容器后检查行数。不会修改现有 Spring 数据源。可用 docker compose -f compose.mysql-lab.yml stop 停止。
- 如需让单独的 Java 测试实例读取隔离库，在该进程中指定 SPRING_DATASOURCE_URL 为 jdbc:mysql://127.0.0.1:13316/wms_synthetic，用户名 wms_lab，密码取上述专用变量，关闭 Spring SQL 自动初始化并清空 WMS_HEALTH_FILE。按 V18 数据契约另行配置测试用户及仓库授权。样本只在生成当天可用于库存测算。
- 新表 wms_activity 由授权同步任务供数。每仓每单每物料按业务类型合并一行，kind 取 inbound、outbound、purchase、counting，business_day 为单据业务日，due_day 为承诺日，completed_day 缺失代表尚未完成。expected、actual 为计划量和实绩量，盘点分别代表账面、实盘。无数据提示缺失，不默认零。真实系统字段映射与同步任务尚需对接。

## 操作验证

1. **V19、V27** 在 AI 管理的模型与工具页，选择同一模型服务内的知识问答模型。环境变量 WMS_RAG_MODELS 为逗号分隔的模型白名单，默认只允许主模型。密钥、服务地址和通用意图模型不允许页面修改。提示词仅用于回答风格，发布生成新版本，载入旧版再发布可回退。连接测试针对默认模型，会触发真实调用。检索评估只在本地运行，每行输入“问题 | 预期原文”，核对前三条是否包含原文。留存测试汇总，不把样例发给模型。
2. **V21** 先按 V18 安装本地依赖与可信模型。容器部署可将 WMS_MODEL_DIR 指向含 encoder 子目录的本机目录，按需设置 RERANKER_CONTAINER_PATH=/models/reranker，使用 docker compose -f docker-compose.yml -f compose.local-model.yml up --build。运行时禁止自动下载模型。切换权重后更新 WMS_EMBEDDING_REVISION 并重启，从检索测试页按库构建索引。向量仅针对已发布且启用的切片生成，由 Java 按租户、仓库、文档版本和编码器标识存储，授权检索时读取，应用内精确打分。大规模 ANN 检索未实现。
3. **V22 至 V26** 试问“近30天综合运营诊断”。作业与库存任务并行，发现缺货再测算调剂，可添加“结合制度”检索授权原文。仅允许只读业务计划，缺失或冲突的证据降级标注。可复制、重新编辑、停止接收，停止不会撤回已提交的业务请求。运营图表以单据物料行为单位。成本降序按该同额组之前的累计占比划分，低于 80% 为 A，低于 95% 为 B，其余 C，总成本为零不分类。安全库存取当天补货计划，缺值显示未配置。候选调出量扣除已配置的安全库存，未配置时需另行人工核实。
4. **V28** 在 A 仓进入调拨申请，以 MAT002 从 B 仓调入 3 件。换 checker 在 A 仓复核。两边均需同一角色在调入和调出仓具有授权，申请与审批必须不同账号。当日申请、超量、重复、自审、跨仓都由 Java 校验。待执行单仅记录 READY，未执行扣减、锁库、运输、收货或 ERP 回写。审批通过的数量会持续占用可申请额度，需在后续对接执行及冲销后再用于生产。
5. **V29、V30** 在 backend 目录运行 .\.venv\Scripts\python.exe -m wms_agent.preflight 检查配置，不输出凭据。根目录执行 .\scripts\start-lab.ps1 -Verify 进行 H2、Java、MCP 及账号联调。再执行后端 pytest、前端 npm test 和 backend 下的 python -m evaluations.run。合成测试不代表生产认证、模型效果、实际数据质量和运维容量已达标。
