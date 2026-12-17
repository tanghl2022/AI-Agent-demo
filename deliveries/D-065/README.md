# V65 复合意图与证据驱动的补查

2026-12-17，沿用 V64 架构，无数据库、Java 或 MCP 接口变更。重启 Agent 即可加载。启用 VCS 演练时用 PowerShell 7.4 以上运行已有启动脚本并同步启动演练进程。

## 行为与边界

单项明确查询沿用快捷路径。单域规则命中但还有独立子句或因果问题时，交给模型提取目标，校验原文片段和置信度。跨域诊断由两个专业 SubAgent 读取授权证据。模型仅依据状态、风险标志和候选项选核查顺序与下一步。当前仓、日期、权限及参数由程序限定，Java 保留最终权限校验。

最多两次模型调用，一次补查。已有同向明细、范围不符、运营证据不完整、预算不足时禁止扩查。执行摘要复用 execution.steps。设备演练不能证明实际因果。当前仍为有限动作选择，未开放任意工具组合或循环重规划。

## G2 验证

- Python 3.13.9，根目录 pytest 350 项通过，含架构、集成、两个 MCP 契约和模拟决策分支。frontend 下 npm test 52 项通过，npm run build 通过。
- backend 下 python -m evaluations.run --suite all 离线规则 27 项、回答 55 项通过，Agent 退出码 0。跳过的 19 项模型分类另由 --suite intent --live 覆盖。在线意图 46/46，关键 9/9。模型分类单并发 19 例 P50 1825 ms，P95 4159 ms，按最近秩计算。
- python -m evaluations.planning 使用真实模型与隔离读取器。联合诊断 3384 ms，两次调用，输入 883、输出 109，合计 992 Token，V64 同例 1079。库存与单设备 3817 ms，一次调用，496 Token。各一次采样，仅供对照。工具分支测试使用受控返回与模型替身。
- 报告见 backend/evaluations 下 all-offline.json、intent-live.json、planning-live.json。Agent 与 VCS 演练进程已重启。自动审批拒绝了 sim37 登录联测，外部模型接收业务数据的授权范围未确认。未测真实会话首答、端到端延迟和实际仓库消耗。
