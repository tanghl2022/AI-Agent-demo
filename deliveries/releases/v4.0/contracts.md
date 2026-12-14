# 4.0 七日补货 · contracts

GET /api/wms/advice/replenishment/{code}，返回可用量、建议量、到货前最大缺口及期限。

## 本地联合验收

复用 wms_replenishment、wms_sop，校验租户仓库，禁止自动写入。
