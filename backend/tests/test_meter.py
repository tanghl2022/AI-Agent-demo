from types import SimpleNamespace as N
from fastapi import FastAPI
from fastapi.testclient import TestClient
from wms_agent.observability.usage import Usage
from wms_agent.observability.middleware import install_monitor
from wms_agent.observability.reports import summary


def test_trace(monkeypatch):
    app = FastAPI()
    install_monitor(app)
    @app.get("/")
    def emit():
        Usage().on_llm_end(N(generations=[[N(message=N(usage_metadata=dict(input_tokens=10, output_tokens=5)))]]))
        return "secret"
    client = TestClient(app)
    monkeypatch.setenv("PRICE_INPUT_PER_MILLION","2")
    monkeypatch.setenv("PRICE_OUTPUT_PER_MILLION","4")
    trace = client.get("/").headers["x-trace-id"]
    monkeypatch.delenv("PRICE_OUTPUT_PER_MILLION")
    client.get("/")
    first, second = summary(app.state.traces)["recent"]
    assert first["trace"] == trace != second["trace"]
    assert first["cost"] == .00004 and second["cost"] is None
    assert "secret" not in str(first)


def test_tokens_per_stage_and_missing():
    from wms_agent.observability.context import current, stage
    row = dict(input=0,output=0,calls=0,missing=0,tools=[],status=200,ms=3)
    mark = current.set(row)
    try:
        with stage("planning"):
            Usage().on_llm_end(N(generations=[[N(message=N(usage_metadata=dict(input_tokens=10,output_tokens=7)))]]))
        with stage("reasoning"):
            Usage().on_llm_error(TimeoutError())
        report = summary([row])
        assert report["tokens"] == dict(input=10,output=7,total=17,calls=2,missing=1)
        assert report["stages"]["planning"]["total"] == 17
        assert report["stages"]["reasoning"]["missing"] == 1
    finally:
        current.reset(mark)
