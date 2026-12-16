# WMS 独立新库安装（V36）

本机生成的文件为 `local/std_wms_ai.sql`。只运行这一份，按 UTF-8 导入 MySQL 8.0.16+，启用遇错停止。需要建库权限。脚本自行创建并选中 std_wms_ai，不要提前建同名库，不要在原库上改名覆盖，不要重复执行。MySQL DDL 会隐式提交，失败时保留现场检查。无 DROP、旧库拷贝、演示库存、默认共享密码或 MySQL 账号创建。

1. 导入后结果应为 36 张实体表、34 项菜单，platform 授权 31 项。租户 default，管理员 admin，一号仓 WH001。库存查询员、业务申请员、业务审批员和运维查看员是可分配的独立角色。使用不同业务账号处理申请和审批。冻结申请、冻结审批、运维监控不自动授予平台管理员。
2. 在生成文件的 Windows 账号下运行 `.\deliveries\mysql-full\Show-InitialPassword.ps1`，在私密终端查看初始密码并保存在密码管理器。不要分享密码或上传 local 文件夹。SQL 仅含与 Java 对应的随机盐和 PBKDF2 校验值。
3. 在独立 wms-service 进程使用 SPRING_DATASOURCE_URL 指向新库，配置该库的应用账号和连接密码。设置 SPRING_SQL_INIT_MODE=never、WMS_BOOTSTRAP_ENABLED=false，移除 WMS_HEALTH_FILE。MCP 和前端要连接该独立服务。不要用 start-lab.ps1 验证 MySQL，实验脚本始终启动隔离的 H2 实例。
4. 使用真实数据前按租户和仓库核对归属，单独接入库存、批次、最近30天日数据、在途采购及当日发布记录。未发布快照时分析会提示缺少数据。旧库的堆垛机任务与事件表不属于此版本 wms-service 的发布表，不迁移旧设备数据。

## 异机重新生成

Windows PowerShell 7.2+ 运行 `.\deliveries\mysql-full\New-WmsDatabase.ps1`，默认读取相邻 wms-service 仓库的正式发布 SQL，可用 -Release 指定 db/release 目录。生成器拒绝覆盖现有 local。每次生成的 SQL 与加密密码必须配套。以 V6_fresh 多租户结构替代 V1～V4 和旧 V25 冻结表，只合并当前发布链的 DDL、索引与菜单，不执行旧库导入或存量租户回填。

## 隔离验证

在项目根目录，已有 scripts/start-lab.ps1 -Verify 生成的 Java 类时执行以下命令。测试使用 H2 MySQL 模式，替换事务起始语法，跳过 MySQL 专属建库和 information_schema 结果查询，不连接外部库。

```powershell
$cp = ((Get-Content .venv/verify-v6/run.txt -Raw).Split('"'))[1]
.\deliveries\mysql-full\Show-InitialPassword.ps1 | java -ea "-Dfile.encoding=UTF-8" -cp "$cp" deliveries/mysql-full/VerifyDatabase.java deliveries/mysql-full/local/std_wms_ai.sql
```
