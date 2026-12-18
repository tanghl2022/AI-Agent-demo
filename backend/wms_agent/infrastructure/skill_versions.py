"""复用 Agent 技术运行库。独立线程和命名空间隔离会话与配置历史。"""
from hashlib import sha256
import json

from langgraph.checkpoint.base import empty_checkpoint


class SkillVersions:
    def __init__(self, saver, pool):
        self.saver = saver
        self.pool = pool

    @staticmethod
    def config(scope):
        digest = sha256(json.dumps(scope).encode()).hexdigest()
        return {"configurable": {"thread_id": "skills-" + digest, "checkpoint_ns": "skill_versions"}}

    async def latest(self, scope):
        row = await self.saver.aget(self.config(scope))
        return json.loads(row["channel_values"]["snapshot"]) if row else None

    async def history(self, scope):
        return [json.loads(row.checkpoint["channel_values"]["snapshot"])
                async for row in self.saver.alist(self.config(scope))]

    async def append(self, scope, expected, data):
        """同仓发布串行化。使用单调递增的版本键，避免依赖不同机器的时钟。"""
        config = self.config(scope)
        async with self.pool.connection() as conn, conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                               (config["configurable"]["thread_id"],))
            head = await self.latest(scope)
            if expected != (head["revision"] if head else 0):
                return False
            checkpoint = empty_checkpoint()
            checkpoint["id"] = f"{expected + 1:020d}"
            checkpoint["channel_values"] = {"snapshot": json.dumps(data, ensure_ascii=False)}
            checkpoint["channel_versions"] = {"snapshot": expected + 1}
            await self.saver.aput(config, checkpoint, {}, checkpoint["channel_versions"])
            return True
