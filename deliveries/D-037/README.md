# V37 独立知识库、立库明细与经营诊断

本机已执行。使用 scripts/start-postgres.ps1 运行双数据源版本。启动器从 Windows DPAPI 读取知识库凭据。直接从 IDEA 启动时必须提供 WMS_KB_URL、WMS_KB_USER、WMS_KB_PASSWORD，未指定 URL 时为兼容旧环境读取业务库旧表。新旧表不自动同步，切换后切勿混用。授权由 Java 基于业务库会话和角色实时判定，知识写入单独事务。跨库不提供分布式事务和外键。向量索引仍采用原有编码和检索实现。

## 部署顺序

1. 依赖 pg-full 的既有 PostgreSQL 库及权限组。在维护窗口暂停旧 Java，执行 ./deliveries/D-037/Initialize.ps1 knowledge。仅适用旧表没有文档、使用记录、策略或评测时。脚本复制库定义及授权，保留旧表。发现已有文档时停止并另做迁移。-Retry 仅适用于确认未提交且本地密文存在的情况。
2. 仅测试环境可选执行 ./deliveries/D-037/Initialize.ps1 simulation。在 std_wms_ai 执行 storage.sql 建立三张立库表，只有 sim37 会生成分格。模拟环境再执行 donor.sql。上线不加载模拟租户。物料与位置按租户和仓库关联，位置数量从分格汇总，不能代替可用量或实盘结果。
3. 重新打包 Java，指定新 jar 启动。测试租户仅首次执行 ./deliveries/D-037/Check-Simulation.ps1 -SeedKnowledge，通过前端代理发布明确标注的模拟规程。后续去掉开关。模拟租户为 sim37，账号 admin，凭据由 Show-SimulationPassword.ps1 在私密终端读取。跨日后可在业务库手工运行 refresh-simulation.sql，仅延续模拟快照，不刷新作业历史。脚本已验证同日不重复发布，跨日分支尚未实际运行。

## 参考关系与限制

参考 treasury-brain 的 StorageMatboxMapper.xml 和 sz_vms 的 storage_area_info、storage_shelf_table、storage_cell_info、storage_matbox_table、storage_matbox_lattice、storage_matbox_mat。将库区和货架编码、排列表层位置保存在 wms_cell，wms_box 关联库位，wms_box_slot 关联分格、批次和物料。未复制参考库业务行，未接入设备控制。当前仅支持只读查询，未实现实物移动、流水回放和盘点差异处理。现有 wms_inventory_location 仍为旧位置汇总，未自动同步。

验收时检查库存报表的“查库位”、知识中心、智能助手“经营诊断 MAT002”。接口实测两格共 100 件、可用 5 件、按期缺 15 件、延期两天调拨后缺 30 件。默认租户未导入库存，预期显示快照缺失。Java 4 项、Python 210 项、Agent 146 项、真实模型意图 8 项、关键题 4 项、回答 55 项、前端 20 项及构建通过。通过 HTTP 验证，未做浏览器逐页验收。
