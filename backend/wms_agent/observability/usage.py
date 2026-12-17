"""模型回调、实际用量和单价计算。"""
from math import isfinite
from os import getenv

from langchain_core.callbacks import BaseCallbackHandler

from .context import current, now, _stage


def record_usage(usage, name="unknown", start=None, ok=True, phase=None):
    row = current.get()
    if row is None:
        return
    phase = phase or _stage.get()
    part = row.setdefault("stages", {}).setdefault(
        phase, dict(calls=0, input=0, output=0, missing=0))
    valid = isinstance(usage, dict) and all(
        type(usage.get(k)) is int and usage[k] >= 0 for k in ("input_tokens", "output_tokens"))
    details = usage.get("input_token_details") if valid else None
    cached = details.get("cache_read") if isinstance(details, dict) else None
    known = type(cached) is int and 0 <= cached <= usage["input_tokens"]
    end = now()
    event = dict(name=name or "unknown", start=start or end, ms=max(0,end-(start or end)),
                 phase=phase, ok=ok, calls=0, input=0, output=0, missing=0)
    row.setdefault("models", []).append(event)
    for bucket in (row, part, event):
        bucket["calls"] += 1
        if known:
            bucket["cacheCalls"] = bucket.get("cacheCalls", 0) + 1
            bucket["cached"] = bucket.get("cached", 0) + cached
        if not valid:
            bucket["missing"] += 1
        else:
            bucket["input"] += usage["input_tokens"]
            bucket["output"] += usage["output_tokens"]


class Usage(BaseCallbackHandler):
    run_inline = True

    def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
        row = current.get()
        if row is not None:
            params = kwargs.get("invocation_params") or {}
            row.setdefault("_runs", {})[run_id] = (now(), params.get("model"), _stage.get())

    def finish(self, message, run_id, ok):
        start, name, phase = (current.get() or {}).get("_runs", {}).pop(run_id, (None,None,None))
        meta = getattr(message, "response_metadata", {}) or {}
        record_usage(getattr(message, "usage_metadata", None), meta.get("model_name") or name, start, ok, phase)

    def on_llm_end(self, response, **kwargs):
        for batch in response.generations or [[]]:
            message = getattr(batch[0], "message", None) if batch else None
            self.finish(message, kwargs.get("run_id"), True)

    def on_llm_error(self, error, **kwargs):
        self.finish(None, kwargs.get("run_id"), False)


def cost(row):
    if row["missing"] or any(m["phase"] in ("embedding","rerank") for m in row.get("models", [])):
        return None
    try:
        rates = [float(getenv("PRICE_"+k.upper()+"_PER_MILLION", "")) for k in ("input","output")]
    except ValueError:
        return None
    if all(isfinite(v) and v >= 0 for v in rates):
        cached = 0
        cache_rate = rates[0]
        if getenv("PRICE_CACHE_READ_PER_MILLION"):
            if row.get("cacheCalls") != row["calls"]:
                return None
            try:
                cache_rate = float(getenv("PRICE_CACHE_READ_PER_MILLION"))
            except ValueError:
                return None
            if not isfinite(cache_rate) or cache_rate < 0:
                return None
            cached = row["cached"]
        return (rates[0]*(row["input"]-cached) + cache_rate*cached + rates[1]*row["output"])/1e6
