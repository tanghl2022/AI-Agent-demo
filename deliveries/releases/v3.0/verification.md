# 3.0 验证
G1 自检限定为共享制度的精确主题查询。G2 隔离验证通过。Java 测试装入 F 的已发布 v1、v2 和草稿 v3，选中 v2；缺少凭证和不存在主题均拒绝。MCP 首次测试发现 dict 未产生 structuredContent，改用 dict[str, Any] 后 3 个工具契约案例全部通过，总计 108 项 Python 回归通过。

正例输入 /sop F，答案应含 [SOP F v2]。若上游返回 X、令牌错误或数据缺失，不能引用内容。测试入口见 backend/tests/test_advice.py。


## 本机联合验收 G2 · 2026-12-14

查询制度 FREEZE 返回已发布制度 v1。另测查看主题操作规程、错误后缀、错误主题和令牌拒绝。仍为精确主题检索。 复跑方式见上级 README。
