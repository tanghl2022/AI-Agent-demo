from wms_agent.observability.context import current
from wms_agent.observability.usage import record_usage,cost
from wms_agent.observability.reports import totals


def test_cache_coverage_and_price(monkeypatch):
    for key, price in [("INPUT","2"),("OUTPUT","4"),("CACHE_READ","1")]:
        monkeypatch.setenv(f"PRICE_{key}_PER_MILLION",price)
    row=dict(input=0,output=0,missing=0,calls=0)
    token=current.set(row)
    try:
        record_usage(dict(input_tokens=10,output_tokens=1,input_token_details=dict(cache_read=4)))
        assert cost(row)==20/1e6
        record_usage(dict(input_tokens=10,output_tokens=1,input_token_details=dict(cache_read=11)))
        assert cost(row) is None
        assert totals(row["models"])["cacheCalls"]==1
        assert totals([row])["total"]==22
    finally:
        current.reset(token)
