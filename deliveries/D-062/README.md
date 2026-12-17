# V62 · Agent 运行监控

## 升级

1. 由 PostgreSQL 所有者在 **wms_agent** 执行 [upgrade.sql](upgrade.sql)，可重复执行。只增加技术表、索引和 wms_agent_app 的读写授权（SELECT、INSERT）。业务库和知识库不变。先前的 sim37 角色脚本无需重跑。
2. 部署新前端并重启 Agent。使用本地启动器时，在原 Agent 退出后执行 `./scripts/start-postgres.ps1 -Services agent`。演练环境保持原有 VCS 启动设置。旧版后端返回 404 时保留原面板。
3. 在当前仓发起一次只读问答，以有 monitor:read 的账号打开系统管理 → Agent运行监控，选择今天，点击查询。核对请求编号、模型次数、接口及工具调用。在无内存降级提示时重启 Agent，再按编号验证历史记录。
4. 代码回退不删除监控数据。数据表按请求开始时间建立索引，保留周期由部署方的技术审计策略决定，应用不自动删除。旧版内存记录无历史补录。

## 统计口径

- 北京时间，查询区间含开始不含结束，最长 31 天。按仓库和时段读取最近 10000 条再筛选，超出时提示。每页 20 条。模型筛选匹配整次请求。降级状态仅保留本进程最近 500 条 HTTP 请求中的匹配项，写入失败不会阻断问答。
- 每条记录包含账号、路由模板、意图编码（如有）、Trace ID 和技术指标。无原文、回答、工具参数、调用密钥。聊天请求即使模型调用为零也保留。普通管理查询、登录鉴权与监控刷新不计入。工具按执行尝试统计，包含重试，不重复叠加编排节点。
- 模型按 LangChain 回调、在线向量化及在线精排请求统计。未上报用量单列。离线向量计算不计入外部模型调用。供应商内部重试不可见。费用沿用 PRICE_INPUT_PER_MILLION 和 PRICE_OUTPUT_PER_MILLION，未配置、缺量或混合向量化和精排时不估算。首答为服务端首段答案就绪时间，未逐字流式输出时不能推断供应商首 Token 或净生成速度。
- 历史表一条 JSONB 快照包含并发模型和工具调用，按请求结束写入。权限沿用 Java 实时授权，不从查询参数接收租户或仓库。

## G2

根目录 backend/.venv/Scripts/python.exe -m pytest -q 通过 322 项。backend 下 .venv/Scripts/python.exe -m evaluations.run --suite agent 通过 218 项，与全量回归有重叠。frontend 下 npm test 通过 44 项，npm run build 通过。独立 PostgreSQL 连续升级两次后用 wms_agent_app 验证写入、跨连接查询及跨仓隔离。
