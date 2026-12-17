"""固定可信 Server 的只读工具发现与执行，连接不跨异步任务共享。"""
import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta
import ssl
import certifi
import httpx
from jsonschema import Draft202012Validator, ValidationError
from langchain_core.tools import StructuredTool
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from .config import McpSettings
from .result_mapper import failure, map_result

from .registry import Executor, REGISTRY

# Share only the verified trust store. Session headers and cookies stay request-local.
_TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())


ALLOWED_TOOLS = tuple(k for k, v in REGISTRY.items() if v.group == "inventory")


@asynccontextmanager
async def session(settings: McpSettings, *, forward_identity=True):
    headers = {"Authorization": f"Bearer {settings.token}"} if settings.token else {}
    from wms_agent.security.context import principal
    who = principal.get() if forward_identity else None
    if who and who.get("_session"):
        headers["X-Wms-Session"] = who["_session"]
    elif who:
        for header, key in (("Tenant","tenant"), ("Warehouse","warehouse"), ("User","sub"), ("Role","role")):
            headers["X-Wms-" + header] = who[key]
    from wms_agent.observability.context import trace_id
    headers["X-Trace-Id"] = trace_id()
    async with httpx.AsyncClient(headers=headers, timeout=settings.timeout, trust_env=False, verify=_TLS_CONTEXT) as http:
        async with streamable_http_client(settings.url, http_client=http) as (read, write, _):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=settings.timeout)) as client:
                await client.initialize()
                yield client


def make_tool(remote, settings: McpSettings) -> StructuredTool:
    if remote.name not in ALLOWED_TOOLS:
        raise ValueError("未注册的库存工具")
    executor = Executor(remote.name, settings.timeout)
    validator = Draft202012Validator(remote.inputSchema)

    async def call(**arguments) -> dict:
        try:
            validator.validate(arguments)
            code = arguments.get("material_code")
            if not isinstance(code, str) or not code.strip() or len(code) > 128 or set(arguments) != {"material_code"}:
                return failure("INVALID_ARGUMENTS", "请提供有效的物料编码")
            async def invoke():
                async with session(settings) as client:
                    result = await client.call_tool(remote.name, arguments)
                    return map_result(result, remote.name, code)
            return await executor.read(invoke)
        except ValidationError:
            return failure("INVALID_ARGUMENTS", "工具参数不符合查询要求")
        except TimeoutError:
            return failure("MCP_TIMEOUT", "MCP 查询超时，请稍后重试")
        except Exception:
            # SDK 可能用 ExceptionGroup 传播网络/协议错误；不泄漏正文或凭据。
            # CancelledError 继承 BaseException，继续向上传播。
            return failure("MCP_UNAVAILABLE", "MCP 服务不可用或协议调用失败")

    return StructuredTool.from_function(name=remote.name, description=remote.description or remote.name,
        args_schema=remote.inputSchema, coroutine=call, metadata={"transport": "mcp", "server": "wms", "version": executor.policy.version,
                                             "risk": executor.policy.risk, "permission": executor.policy.permission})


async def list_remote(settings, *, forward_identity=False):
    """按服务完整读取分页目录。部分结果、重复名称和游标循环均不可发布。"""
    async with asyncio.timeout(settings.timeout):
        async with session(settings, forward_identity=forward_identity) as client:
            tools, cursor = {}, None
            for _ in range(settings.discovery_pages):
                page = await client.list_tools(cursor=cursor)
                for tool in page.tools:
                    if tool.name in tools:
                        raise ValueError("工具名重复")
                    tools[tool.name] = tool
                cursor = page.nextCursor
                if not cursor:
                    return tools
            raise ValueError("工具列表分页超限")


def declared_read(tool):
    """MCP 注解只用于收紧本地准入规则。"""
    hints = tool.annotations
    return bool(hints and hints.readOnlyHint is True and hints.destructiveHint is False)


async def discover_wms_tools(settings: McpSettings) -> list[StructuredTool]:
    try:
        tools = await list_remote(settings, forward_identity=True)
        discovered = {k: t for k, t in tools.items() if k in ALLOWED_TOOLS}
        if not all(map(declared_read, discovered.values())):
            raise ValueError("工具缺少明确只读声明")
        if set(discovered) != set(ALLOWED_TOOLS):
            raise ValueError("缺少必需库存工具")
        for remote in discovered.values():
            Draft202012Validator.check_schema(remote.inputSchema)
            schema = remote.inputSchema
            if schema.get("type") != "object" or set(schema.get("properties", {})) != {"material_code"} or schema["properties"]["material_code"].get("type") != "string" or schema.get("required") != ["material_code"]:
                raise ValueError("库存工具输入契约不兼容")
        return [make_tool(discovered[name], settings) for name in ALLOWED_TOOLS]
    except Exception as exc:
        raise RuntimeError("WMS MCP 工具发现失败，请检查服务地址、连接和工具契约") from exc
