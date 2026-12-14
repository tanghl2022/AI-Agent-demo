# 2.0 调查可靠性 · contracts

物料与调查目标不匹配时返回失败并排除证据。非法数量拒绝提供库存。

## 第二轮增量

查询失败返回 FAILED、脱敏 answer 与 error_code，结束事件配对。取消补参返回 CANCELLED。旧 Java 400 只识别指定物料不存在消息。

## 本地联合验收

隔离进程绑定回环，验签共享开发令牌，默认应用不接收测试身份。

## 5173 本机开发

APP_ENV=development 且 DEV_AUTH_ENABLED=true 时校验三个 DEV ID，校验回环、来源和代理地址。
