import asyncio
import os
import selectors
import sys

import uvicorn


def selector_loop_factory():
    """
    Windows 下显式创建 SelectorEventLoop。

    psycopg AsyncConnection 不支持 ProactorEventLoop，
    因此 LangGraph AsyncPostgresSaver 必须运行在 SelectorEventLoop 上。
    """
    return asyncio.SelectorEventLoop(
        selectors.SelectSelector()
    )


async def main():
    from wms_agent.config import load_settings
    local = load_settings().dev_auth_enabled or os.getenv("WMS_AGENT_LOOPBACK") == "true"
    config = uvicorn.Config(
        "wms_agent.application:app",
        host="127.0.0.1" if local else "0.0.0.0",
        proxy_headers=not local,
        port=8000,
        reload=False,
        log_level="info",
    )

    server = uvicorn.Server(config)

    await server.serve()


if __name__ == "__main__":
    # Runner 从 Python 3.11 起支持 loop_factory，仅 Windows 需要显式选择。
    with asyncio.Runner(loop_factory=selector_loop_factory if sys.platform == "win32" else None) as runner:
        runner.run(main())
