from wms_agent.security.publication import public
from wms_agent.apps.warehouse.agent.events.sse_encoder import encode_sse
from wms_agent.apps.warehouse.agent.events.agent_event import AgentEvent


def test_redact_nested_without_mutating():
    raw={"message":"MAT001 Bearer private","nested":[{"Authorization":"private","name":"MAT002"}]}
    assert "private" not in str(public(raw))
    assert "MAT002" in str(public(raw)) and "private" in str(raw)


def test_sse_body():
    value="ws_"+"a"*64
    event=AgentEvent(eventId="i",requestId="r",conversationId="c",eventType="done",sequence=1,
                     data={"answer":"库存 "+value,"details":{"password":"secret"}})
    body=encode_sse(event)
    assert value not in body and "secret" not in body and "库存" in body
