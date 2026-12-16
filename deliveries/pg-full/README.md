# V36 PostgreSQL 16 全新安装

仅用于新建 std_wms_ai 和 wms_knowledge。允许复用已有 V36 wms_agent，给新角色授予指定表权限，保留原表及数据。新 Agent 空库由应用后续初始化。知识库预留，V36 的 kb 表仍由 Java 管理。未迁移 MySQL 数据。

在项目根目录使用 Windows PowerShell 7.2+，相邻目录需有 wms-service。仅首次执行前两步，使用本机管理员连接。跨库操作不能整体回滚，遇错核实已创建的对象，不要重复安装。

~~~powershell
./deliveries/pg-full/New-WmsDatabase.ps1
psql -X -h 127.0.0.1 -U postgres -d postgres -f deliveries/pg-full/install.psql
psql -X -h 127.0.0.1 -U postgres -d std_wms_ai -v ON_ERROR_STOP=1 -f deliveries/pg-full/verify.sql
~~~

local 目录含密码校验值和当前 Windows 用户绑定的密文，禁止提交。仅在私密终端执行 ./deliveries/pg-full/Show-InitialPassword.ps1 查看 default / WH001 / admin 的初始密码。

## Windows 本机运行与验收

本机已完成初始化，直接运行以下命令。启动需 PowerShell 7.4+、Java 17、Node、已安装依赖的 backend/.venv 和 frontend/node_modules。端口已占用时不重复启动。仅监听回环地址，关闭开发身份、提案工具、自动初始化和文件快照。模型配置取自 backend/.env。

~~~powershell
./scripts/start-postgres.ps1
./scripts/check-postgres.ps1
~~~

启动脚本默认使用 local/wms-service.jar。更新 Java 后在相邻 Java 仓库执行 Maven package，再用 -Jar 指定新生成的可执行 jar。验收脚本使用初始管理员密码，会产生登录、退出审计和聊天历史。改密后不要反复尝试旧密码。health-check.sql 对 default / WH001 做只读检查，缺当日发布记录时无法提供库存分析。

### 在其他主机复用

runtime.psql 适用于已有 V36 检查点和审计表的 wms_agent。全新 Agent 空库须由所有者先完成 LangGraph setup 和审计表迁移，升级时也由所有者迁移。应用仅检查版本。使用现有权限组，首次运行 ./deliveries/pg-full/Initialize-Runtime.ps1 创建普通登录账号，仅适用于本机 PostgreSQL 16 安装路径。生成的 local/runtime.xml 绑定 Windows 用户，不可提交或跨机复用。服务端和 MCP 共用独立的服务令牌，Agent 与 MCP 共用另一枚访问令牌。启动器覆盖原 .env 数据源，手动运行 Python 入口不会自动加载这些覆盖项。

知识库仍通过 Java 访问 std_wms_ai 的 kb 表。wms_knowledge 尚未接入。无 MySQL 数据迁移或业务写操作验收。

## 知识库管理页性能回归

在本机运行 ./scripts/check-postgres.ps1 -KnowledgeSamples 10。每轮通过 5173 并发请求 bases 和 roles，计时到两个响应体均已接收，不含登录及浏览器渲染。不要使用其他用户会话，避免输出令牌或业务内容。

2026-12-16 本机 default / WH001，空知识库。原页面串行三轮合计分别为 10125、11566、10005 毫秒。复用进程内 TLS 信任配置并并发读取后，十轮为 437、429、403、356、350、357、288、369、351、383 毫秒。证书更新后需重启 Agent 和 MCP。每次仍建立独立会话并实时鉴权，未缓存权限或业务结果。该数据仅为本机基线，未覆盖大规模文档及多用户压测。
