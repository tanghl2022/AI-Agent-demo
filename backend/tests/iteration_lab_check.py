"""Explicit integration suite, run after scripts/start-lab.ps1 -Verify with the compiled synthetic fixture."""
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.integrations.mcp.advice import advice_reader
from wms_agent.integrations.mcp.capabilities import capabilities
from wms_agent.lab import fixture_mcp, lab_app, ORIGIN


async def test_workspace(monkeypatch, tmp_path):
    import json
    from datetime import date
    from pathlib import Path
    sample = json.loads((Path(__file__).parents[1] / "evaluations/health-synthetic.json").read_text())
    monkeypatch.setenv("WMS_HEALTH_FILE", str(tmp_path / "{tenant}-{warehouse}.json"))
    for tenant, warehouse in [("lab","demo"),("sandbox","A"),("sandbox","B")]:
        data = dict(sample, tenant=tenant, warehouse=warehouse, day=date.today().isoformat())
        (tmp_path / f"{tenant}-{warehouse}.json").write_text(json.dumps(data))
    async with fixture_mcp(include_java=True) as (settings, system):
        service = AgentService(None, advice_reader(settings))
        service.access_settings = settings
        model = SimpleNamespace(model_name="offline", ainvoke=AsyncMock(return_value=SimpleNamespace(content="OK")))
        service.capabilities = partial(capabilities, settings, model)
        transport = httpx.ASGITransport(app=lab_app(service, system))
        async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin":ORIGIN}) as client:
            (await client.get("/")).raise_for_status()
            payload = dict(conversationId="check", message="probe")
            assert (await client.post("/api/agent/capabilities", json=payload)).status_code == 403
            model.ainvoke.assert_not_awaited()
            login = await client.post("/api/system/login",json=dict(tenant="sandbox",user="admin",password="Demo-Admin-2026"))
            login.raise_for_status()
            client.headers["Authorization"] = "Bearer " + login.json()["token"]
            info = (await client.post("/api/agent/capabilities",json=payload)).json()
            assert info["state"]=="连通" and any(t["name"]=="wms_decisions" and t["available"] for t in info["tools"])
            base = "/api/system/manage/"
            turn = dict(thread="abc",id="one",question="库存健康",answer="测试")
            (await client.post(base+"history",json=turn)).raise_for_status()
            assert (await client.get(base+"history")).json()[0]["answer"]=="测试"
            assert (await client.get(base+"trends")).json()[0]["items"]==len(sample["items"])
            assert any(row["priority"]=="P1" for row in (await client.get(base+"inbox")).json())
            report = await client.post("/api/agent/health",json=dict(payload,message="跨仓调拨建议"))
            assert report.json()["health"]["rows"][0]["plan"]["offers"]==[]
            changed = await client.post("/api/system/switch",json=dict(warehouse="B",role="platform"))
            client.headers["Authorization"] = "Bearer "+changed.json()["token"]
            assert (await client.get(base+"history")).json()==[]
