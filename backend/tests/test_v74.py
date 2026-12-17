from wms_agent.observability.context import current, execution_summary


def test_optional_card():
    token=current.set(dict(calls=0,tools=[],input=0,output=0,missing=0,_steps=[{"label":"查询","status":"SUCCESS"}]))
    try:
        data=execution_summary()
        assert data["card"]==dict(version=1,type="execution")
        assert data["execution"]["steps"][0]["label"]=="查询"
        assert "card" not in execution_summary()
    finally:
        current.reset(token)
