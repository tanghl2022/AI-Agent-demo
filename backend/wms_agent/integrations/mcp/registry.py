"""Immutable tool policy. Execution state is scoped to one application instance."""
import asyncio
from dataclasses import dataclass
from time import monotonic
from types import MappingProxyType

from wms_agent.apps.warehouse.models.records import RECORDS_BINDING
from .result_mapper import failure


@dataclass(frozen=True)
class Policy:
    permission: str
    group: str
    version: str = "1.0"
    risk: str = "READ"
    concurrency: int = 8
    attempts: int = 2
    binding: str | None = None  # 本地批准的复合规划参数及结果适配器

    @property
    def server(self):
        return "VCS" if self.group == "vcs" else "WMS"


RECORDS = "wms_inventory_records"
REGISTRY = MappingProxyType({
    "vcs_device_overview": Policy("inventory:read", "vcs", attempts=1),
    "vcs_device_status": Policy("inventory:read", "vcs", attempts=1),
    "vcs_active_alarms": Policy("inventory:read", "vcs", attempts=1),
    "wms_query_stock": Policy("inventory:read", "inventory"),
    "wms_query_locations": Policy("inventory:read", "inventory"),
    "wms_aging": Policy("inventory:read", "advice"),
    RECORDS: Policy("inventory:read", RECORDS_BINDING, binding=RECORDS_BINDING),
    "wms_overview": Policy("inventory:read", "documents", attempts=1),
    "wms_documents": Policy("inventory:read", "documents"),
    "wms_trace": Policy("inventory:read", "advice"),
    "wms_activity": Policy("inventory:read", "advice"),
    "wms_decisions": Policy("inventory:read", "advice"),
    "wms_shortage": Policy("inventory:read", "advice"),
    "wms_sop": Policy("inventory:read", "advice"),
    "wms_replenishment": Policy("inventory:read", "advice"),
    "proposal_inspect": Policy("inventory:read", "workflow", attempts=1),
    "proposal_create": Policy("freeze:request", "workflow", risk="PROPOSE", attempts=1),
    "proposal_decide": Policy("freeze:approve", "workflow", risk="APPROVAL", attempts=1),
})
TRANSIENT = {"UPSTREAM_TIMEOUT", "UPSTREAM_UNAVAILABLE", "MCP_UNAVAILABLE"}


class Executor:
    def __init__(self, name, timeout, *, clock=monotonic):
        self.name = name
        self.policy = REGISTRY[name]
        self.timeout = timeout
        self.slots = asyncio.Semaphore(self.policy.concurrency)
        self.failures = 0
        self.blocked_until = 0
        self.clock = clock

    async def read(self, invoke):
        from wms_agent.observability.context import current, now

        async def attempt():
            start = now()
            result = None
            try:
                result = await invoke()
                return result
            finally:
                if current.get() is not None:
                    server = self.policy.server
                    current.get()["tools"].append(dict(name=self.name, server=server, start=start,
                        ms=max(0,now()-start), ok=bool(result and result.get("success"))))

        return await self._read(attempt)

    async def _read(self, invoke):
        from wms_agent.security.context import allowed
        if self.policy.risk != "READ" or not allowed(self.policy.permission):
            return failure("FORBIDDEN", "不允许调用此工具")
        try:
            async with asyncio.timeout(self.timeout), self.slots:
                if self.clock() < self.blocked_until:
                    return failure("MCP_UNAVAILABLE", "工具暂时不可用")
                for attempt in range(self.policy.attempts):
                    if attempt:
                        await asyncio.sleep(0.05)
                    try:
                        result = await invoke()
                    except TimeoutError:
                        raise
                    except Exception:
                        result = failure("MCP_UNAVAILABLE", "无法访问工具")
                    error = result.get("error")
                    code = error.get("code") if isinstance(error, dict) else error
                    if code not in TRANSIENT:
                        self.failures = 0
                        return result
        except TimeoutError:
            result = failure("MCP_TIMEOUT", "MCP 查询超时")
        self.failures += 1
        if self.failures >= 3:
            self.blocked_until = self.clock() + 15
        return result
