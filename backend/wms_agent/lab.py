"""保留 python -m wms_agent.lab 命令。"""
import asyncio
from .development.lab import main

if __name__ == "__main__":
    asyncio.run(main())
