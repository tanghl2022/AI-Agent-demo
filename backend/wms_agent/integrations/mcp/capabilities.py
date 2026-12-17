"""应用实例独享发现快照。仅可信本地策略决定可进入规划的工具。"""
import asyncio
import os
from contextlib import asynccontextmanager
from .bindings import ADAPTERS
from wms_agent.security.context import allowed, principal
from .client import list_remote, declared_read
from .registry import REGISTRY


class ToolDirectory:
    def __init__(self, settings, vcs=None):
        self.servers = {"WMS": settings}
        if vcs:
            self.servers["VCS"] = vcs
        self.snapshot = {}
        self.lock = asyncio.Lock()
        self.readers = {}
        for name, policy in REGISTRY.items():
            adapter = ADAPTERS.get((policy.server, policy.binding))
            source = self.servers.get(policy.server)
            if adapter and source and source.token and policy.risk == "READ":
                self.readers[name] = adapter(source, name)

    async def refresh(self):
        """各服务独立失败，刷新失败立即撤销对应动态绑定。"""
        async def discover(settings):
            try:
                return await list_remote(settings)
            except Exception:
                return None

        async with self.lock:
            pages = await asyncio.gather(*(discover(s) for s in self.servers.values()))
            self.snapshot = dict(zip(self.servers, pages))

    @asynccontextmanager
    async def running(self):
        await self.refresh()

        async def refresh_loop():
            while True:
                await asyncio.sleep(self.servers["WMS"].refresh_seconds)
                await self.refresh()

        worker = asyncio.create_task(refresh_loop())
        try:
            yield self
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    def eligible(self, name):
        """绑定前核对服务、只读提示、参数形状及本地读取器。"""
        policy = REGISTRY.get(name)
        if not policy or policy.risk != "READ" or name not in self.readers:
            return False
        tool = (self.snapshot.get(policy.server) or {}).get(name)
        if not tool or not declared_read(tool):
            return False
        return self.readers[name].compatible(tool.inputSchema)

    def bindings(self):
        """目录不缓存用户身份。执行前重新校验当前请求及最新快照。"""
        def bind(name):
            async def invoke(*args):
                if not self.authorized(name):
                    raise PermissionError
                return await self.readers[name].read(*args)
            return invoke
        return {name: (REGISTRY[name].binding, bind(name)) for name in self.readers if self.authorized(name)}

    def authorized(self, name):
        return bool((principal.get() or {}).get("_session") and self.eligible(name)
                    and allowed(REGISTRY[name].permission))

    def rows(self):
        """管理端展示未审批能力，绝不把远端描述当作系统指令。"""
        for server, tools in self.snapshot.items():
            policies = {k: v for k, v in REGISTRY.items() if v.server == server}
            known = set(policies)
            if server == "WMS":
                known.add("wms_knowledge")
            for name in sorted(known.union(tools or {})):
                tool = (tools or {}).get(name)
                policy = policies.get(name)
                knowledge = not policy and name in known
                yield dict(server=server, name=name, available=None if tools is None else bool(tool),
                           permission=policy.permission if policy else "按操作校验" if knowledge else "未授权",
                           risk=policy.risk if policy else "READ / WRITE" if knowledge else "未知",
                           description=tool.description if tool else None,
                           inputSchema=tool.inputSchema if tool else None,
                           outputSchema=getattr(tool, "outputSchema", None),
                           managed=name in known, plannable=bool(policy and self.eligible(name)))


async def capabilities(settings, model, probe, *, vcs=None, directory=None):
    state = "未测试"
    if probe:
        try:
            async with asyncio.timeout(12):
                result = await model.ainvoke("仅回复 OK")
                state = "连通" if result.content else "响应为空"
        except Exception as exc:
            state = "鉴权失败" if getattr(exc, "status_code", None) == 401 or type(exc).__name__ == "OpenAIAuthenticationError" else "连接或调用失败"
    catalog = directory or ToolDirectory(settings, vcs)
    await catalog.refresh()
    return {"model": getattr(model, "model_name", "未标识"), "state": state, "tools": list(catalog.rows()),
            "denseConfigured": bool(os.getenv("WMS_LOCAL_EMBEDDING"))}
