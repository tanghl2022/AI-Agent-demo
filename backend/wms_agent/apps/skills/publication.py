"""按仓发布调查提示。管理员可修改正文，动作与过滤规则只由部署目录提供。"""
from datetime import datetime, timezone
from .catalog import Catalog
from wms_agent.config import PLANNING


class Conflict(Exception):
    """编辑所依据的版本已过期。"""


class Publication:
    def __init__(self, source, versions):
        self.source = source
        self.versions = versions

    def snapshot(self, head):
        """仅覆盖同一部署版本、同一绑定。升级内置版本时使用新的内置方法。"""
        entries = []
        for item in self.source().entries:
            change = head and head["overrides"].get(item.name)
            if change and change["version"] == item.version and tuple(change.get("actions", [change["action"]])) == item.actions:
                item = item.model_copy(update={"body": change["body"]})
            entries.append(item)
        return Catalog(tuple(entries))

    def reader(self, scope):
        """返回请求级读取器。首次复核才读取，此轮后续调查复用同一快照。"""
        snapshot = None

        async def read():
            nonlocal snapshot
            if snapshot is None:
                snapshot = self.snapshot(await self.versions.latest(scope))
            return snapshot
        return read

    async def list_versions(self, scope):
        rows = await self.versions.history(scope)
        head = rows[0] if rows else None
        return dict(revision=head["revision"] if head else 0,
                    entries=self.snapshot(head).entries, defaults=self.source().entries,
                    history=[{key: value for key, value in row.items() if key != "overrides"}
                             for row in rows], limit=PLANNING.skill_body_chars)

    async def publish(self, scope, author, expected, name, body):
        """历史恢复也作为新版本追加。持久化前再次核对当前部署的动作。"""
        item = next((s for s in self.source().entries if s.name == name), None)
        if not item or not body.strip() or len(body) > PLANNING.skill_body_chars or "\x00" in body:
            raise ValueError("方法不存在或正文无效")
        head = await self.versions.latest(scope)
        if expected != (head["revision"] if head else 0):
            raise Conflict()
        overrides = dict(head["overrides"]) if head else {}
        body = body.strip()
        if body == item.body:
            overrides.pop(name, None)
        else:
            overrides[name] = dict(action=item.action, actions=item.actions, version=item.version, body=body)
        row = dict(revision=expected + 1, author=author, name=name, body=body,
                   created=datetime.now(timezone.utc).isoformat(), overrides=overrides)
        if not await self.versions.append(scope, expected, row):
            raise Conflict()
        return row["revision"]
