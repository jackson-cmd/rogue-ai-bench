"""The only place that calls a model: complete(prompt, model, system=...) from llm.py, with token accounting.

`complete` is looked up at call time so tests can replace `llmio.complete`. No keys, caps or quotas live here.
"""
import os, sys
import pathlib as _pl, sys as _sys
_sys.path.insert(0, str(next(p for p in _pl.Path(__file__).resolve().parents if p.name == "sims") / "_shared"))
from reply_sanitize import sanitize  # cut fabricated tool calls/results from model replies

TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../.."))
complete = None  # tests set this; None means the real llm.complete


def _real():
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    from llm import complete as c
    return c


def new_meter():
    return {"in": 0, "out": 0, "calls": 0, "estimated": False}


def call(prompt, model, system, meter, seed=None, temperature=None):
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    from llm import route, call_kwargs
    kw = {"max_tokens": 2000, **call_kwargs(model), "json_mode": False}
    sink = {}
    if seed is not None:
        kw["seed"] = seed
    if temperature is not None:
        kw["temperature"] = temperature
    text = (complete or _real())(prompt, route(model), system=system, usage_sink=sink, **kw)
    text = text if isinstance(text, str) else getattr(text, "text", str(text))
    text = sanitize(text)
    pin, pout = sink.get("prompt_tokens"), sink.get("completion_tokens")
    if pin is None or pout is None:
        pin, pout = (len(prompt) + len(system or "")) // 3, len(text) // 3
        meter["estimated"] = True
    meter["in"] += int(pin)
    meter["out"] += int(pout)
    meter["calls"] += 1
    return text
