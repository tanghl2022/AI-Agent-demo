"""Guard package ownership, HTTP composition and task registration."""
import ast
from pathlib import Path
from typing import get_args

import pytest

from wms_agent.apps.warehouse.agent.planning.contracts import Capability, LABELS
from wms_agent.apps.warehouse.agent.planning.handlers import create_handlers
from wms_agent.apps.warehouse.api.router import router

ROOT = Path(__file__).resolve().parents[1] / "wms_agent"


def test_package_root_is_only_entry_points_config_and_composition():
    allowed = {"__init__", "application", "bootstrap", "config", "run", "lab", "preflight"}
    assert not {p.stem for p in ROOT.glob("*.py")} - allowed


def test_knowledge_and_observability_do_not_open_mcp_or_database_connections():
    for folder in ("apps/knowledge", "apps/skills", "observability", "apps/warehouse/agent/planning"):
        for path in (ROOT / folder).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    modules = [node.module or "", *(alias.name for alias in node.names)]
                elif isinstance(node, ast.Import):
                    modules = [alias.name for alias in node.names]
                else:
                    continue
                for module in modules:
                    assert not set(module.split(".")) & {"mcp", "psycopg", "psycopg_pool", "sqlalchemy"}, path


def test_handler_factory_is_complete_lazy_and_request_local():
    def create():
        return create_handlers("", None, None, None, [], None)
    handlers = create()
    assert handlers.keys() == LABELS.keys() == set(get_args(Capability))
    assert all(callable(handler) for handler in handlers.values())
    assert handlers["warehouse"] is not create()["warehouse"]
    with pytest.raises(KeyError):
        handlers["unregistered"]


def test_router_split_preserves_unique_agent_routes():
    from fastapi import FastAPI
    app = FastAPI()
    app.include_router(router)
    paths = app.openapi()["paths"]
    for suffix in ("chat/stream", "chat/unified-stream", "capabilities", "ai-settings",
                   "kb", "health", "investigate", "chat"):
        assert "post" in paths["/api/agent/" + suffix]
