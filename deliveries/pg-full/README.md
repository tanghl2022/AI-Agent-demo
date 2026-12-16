# V36 PostgreSQL 16 全新安装

仅用于新建 std_wms_ai 和 wms_knowledge。允许复用已有 V36 wms_agent，给新角色授予指定表权限，保留原表及数据。新 Agent 空库由应用后续初始化。知识库预留，V36 的 kb 表仍由 Java 管理。未迁移 MySQL 数据。

在项目根目录使用 Windows PowerShell 7.2+，相邻目录需有 wms-service。仅首次执行前两步，使用本机管理员连接。跨库操作不能整体回滚，遇错核实已创建的对象，不要重复安装。

~~~powershell
./deliveries/pg-full/New-WmsDatabase.ps1
psql -X -h 127.0.0.1 -U postgres -d postgres -f deliveries/pg-full/install.psql
psql -X -h 127.0.0.1 -U postgres -d std_wms_ai -v ON_ERROR_STOP=1 -f deliveries/pg-full/verify.sql
~~~

local 目录含密码校验值和当前 Windows 用户绑定的密文，禁止提交。仅在私密终端执行 ./deliveries/pg-full/Show-InitialPassword.ps1 查看 default / WH001 / admin 的初始密码。

三个角色均为 NOLOGIN 权限组。切换服务前需配置独立登录账号、授予对应组并验证权限。已有 Agent 库保留原 PUBLIC 权限和迁移表所有权，后续迁移由所有者执行。Java 仍需适配 PostgreSQL 驱动及 SQL。
