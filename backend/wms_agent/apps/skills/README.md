# 业务 Skills

仓库业务方法在 warehouse/<方法名>/SKILL.md。请从 [库存方法](warehouse/stock/SKILL.md) 复制目录模板，修改目录名、元数据和正文。每个子目录必须有一份 SKILL.md。

| 字段 | 约定 |
| --- | --- |
| name | 与目录名相同，以小写英文字母开头，仅用小写字母、数字和短横线 |
| description | 简短说明适用场景，供维护者识别 |
| version | 正整数，变更时由维护者递增 |
| action | 已注册的复核动作，当前为 stock、holds、open_inbound、open_outbound |

正文用简短的 Markdown 描述适用证据、调查方法、停止条件和不能推断的结论。正文将随匹配的动作进入模型系统提示，禁止放入密钥、业务明细或脚本。相同动作的多个方法全部按目录名排序组合，请避免重复和相互冲突的指引。

## 发布与验证

仓库根运行 backend/.venv/Scripts/python.exe -m pytest -q backend/tests/test_v130.py backend/tests/test_v129.py。遵循项目回归流程，审查 Git 差异后发布并重启 Agent。首次复核读取所有方法并缓存静态快照，后续每轮只给模型匹配的正文。若目录无效，请检查 Agent 日志，修正后重新验证发布。回滚时恢复上一版已验证的目录并重启。

新方法无需逐项注册 Python。新增动作仍需按能力契约实现读取器和授权校验。此目录与根目录 .agents/skills 下的开发规范分开维护。
