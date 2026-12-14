from types import SimpleNamespace as N
from fastapi import FastAPI
from fastapi.testclient import TestClient
from wms_agent.telemetry import Usage, install_monitor, summary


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
