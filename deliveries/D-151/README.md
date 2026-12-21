# V151 交接记录核查

在当前仓输入“查询单号 A 的交接记录”。请使用实际单号。交出方、接收方和凭证索引仅展示是否登记，不能确认凭证真伪或实物签收。沿用 inventory:read 授权和单据接口，聊天无写入能力。

## 部署

在已部署 wms_activity 和 wms_java 角色的 PostgreSQL 业务库执行一次 upgrade.sql。可在项目根目录执行以下命令，在本机提示时输入密码。

```powershell
psql -X -W -h 127.0.0.1 -p 5432 -U postgres -d std_wms_ai -v ON_ERROR_STOP=1 -f deliveries/D-151/upgrade.sql
```

Java 运行时检测表是否存在，建表后无需重启。该脚本仅建表、索引、关联约束和只读授权。后续由授权业务来源按订单物料行提供数据，不自动复制现场记录。
