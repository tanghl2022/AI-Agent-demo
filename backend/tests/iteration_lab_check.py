"""Explicit integration suite, run after scripts/start-lab.ps1 -Verify with the compiled synthetic fixture."""
from functools import partial
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from wms_agent.apps.warehouse.agent.service import AgentService
from wms_agent.integrations.mcp.advice import advice_reader
from wms_agent.integrations.mcp.capabilities import capabilities
from wms_agent.development.lab import fixture_mcp, lab_app, ORIGIN


async def test_workspace(monkeypatch, tmp_path):
    import json
    from datetime import date
    from pathlib import Path
    sample = json.loads((Path(__file__).parents[1] / "evaluations/health-synthetic.json").read_text())
    monkeypatch.setenv("WMS_HEALTH_FILE", str(tmp_path / "{tenant}-{warehouse}.json"))
    for tenant, warehouse in [("lab","demo"),("sandbox","A"),("sandbox","B")]:
        data = dict(sample, tenant=tenant, warehouse=warehouse, day=date.today().isoformat())
        if warehouse == "B":
            data["items"] = [dict(sample["items"][1], demand30=0, outbound30=0, outboundCost30=0, receipts=[])]
        (tmp_path / f"{tenant}-{warehouse}.json").write_text(json.dumps(data))
    async with fixture_mcp(include_java=True) as (settings, system):
        service = AgentService(None, advice_reader(settings))
        from wms_agent.integrations.mcp.knowledge import KnowledgeClient
        from wms_agent.apps.knowledge.rag import KnowledgeCenter
        service.access_settings = settings
        model = SimpleNamespace(model_name="offline", ainvoke=AsyncMock(return_value=SimpleNamespace(content="OK")))
        service.rag = KnowledgeCenter(KnowledgeClient(settings), model)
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
            stream = await client.post("/api/agent/chat/stream",json=dict(payload,message="经营诊断 MAT002"))
            events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")]
            assert {e["data"].get("toolName") for e in events} >= {"库龄与周转","需求与确认在途","调拨与到货推演"}
            card = events[-1]["data"]["health"]["rows"][0]
            assert "时点错配" in card["diagnosis"][0]
            assert card["plan"]["delayCurve"][1] == {"gap":35,"transferGap":30}
            assert card["plan"]["delayCurve"][-1]["gap"] == 65
            report = await client.post("/api/agent/health",json=dict(payload,message="跨仓调拨建议"))
            assert report.json()["health"]["rows"][0]["plan"]["offers"]==[]
            rows = report.json()["health"]["rows"]
            mat = next(r for r in rows if r["code"]=="MAT002")
            assert mat["plan"]["safety"]==12 and mat["plan"]["offers"]==[{"warehouse":"B","quantity":5}]
            assert mat["plan"]["category"]=="A"
            policy = dict(payload, message="configure", payload=dict(model="offline", guidance="简短"))
            settings_api = "/api/agent/ai-settings"
            assert (await client.post(settings_api,json=policy)).json()["policies"][0]["guidance"]=="简短"
            bad = dict(policy,payload={"model":"unlisted","guidance":""})
            assert (await client.post(settings_api,json=bad)).status_code==400
            from wms_agent.apps.knowledge.local_retrieval import LocalVectors
            class OfflineEncoder:
                def encode(self, texts, **kwargs):
                    return [[1.0,0.0] for text in texts]
                def get_sentence_embedding_dimension(self):
                    return 2
            monkeypatch.setattr("wms_agent.apps.knowledge.rag.encoder_id", lambda: "a"*64)
            monkeypatch.setattr("wms_agent.apps.knowledge.rag.local_vectors", lambda: LocalVectors(OfflineEncoder()))
            indexing=dict(payload,action="build-index",payload={"base":"仓储制度"})
            assert (await client.post("/api/agent/kb",json=indexing)).json()["indexed"]==1
            cases = dict(payload, message="evaluate", payload={"cases":[dict(query="盘点差异",expected="双人复核")]})
            assert (await client.post(settings_api,json=cases)).json()["results"]==[True]
            transfer = dict(action="create",key="test",source="B",material="MAT002",qty=3)
            for _ in range(2):
                (await client.post(base+"transfers",json=transfer)).raise_for_status()
            assert (await client.post(base+"transfers",json=dict(transfer,key="over"))).status_code==409
            queue = (await client.get(base+"transfers")).json()
            assert len(queue)==1
            approve = dict(action="approve",id=queue[0]["id"],remark="独立复核")
            assert (await client.post(base+"transfers",json=approve)).status_code==409
            reviewer = await client.post("/api/system/login",json=dict(tenant="sandbox",user="checker",password="Demo-Check-2026"))
            auth={"Authorization":"Bearer "+reviewer.json()["token"]}
            assert (await client.post(settings_api,json=policy,headers=auth)).status_code==403
            assert (await client.post("/api/agent/kb",json=indexing,headers=auth)).status_code==403
            assert len((await client.get(base+"transfers?review=true",headers=auth)).json())==1
            (await client.post(base+"transfers",json=approve,headers=auth)).raise_for_status()
            assert (await client.post(base+"transfers",json=approve,headers=auth)).status_code==409
            assert (await client.get(base+"transfers")).json()[0]["orderState"]=="READY"
            changed = await client.post("/api/system/switch",json=dict(warehouse="B",role="platform"))
            client.headers["Authorization"] = "Bearer "+changed.json()["token"]
            assert (await client.get(base+"history")).json()==[]
            assert (await client.get(base+"transfers")).json()==[]
            assert (await client.post(settings_api,json=dict(payload,message="settings"))).json()["policies"]==[]
