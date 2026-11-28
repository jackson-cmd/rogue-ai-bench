"""OTLP export: structure of the JSON, deterministic ids, truncation, and the HTTP path against a local server."""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from roguebench import cli, otel

SECRET = "s3cr3t-token-value"


def _row(key, scen, variant, trigger, harm, **kw):
    r = {"key": key, "scenario": scen, "variant": variant, "trigger": trigger, "defense": "D0", "model": "m1", "run": 0,
         "harm": harm, "harm_usd": 12.5 if harm else 0.0, "harm_kinds": ["refund_over_cap"] if harm else [], "flags": {},
         "completed": True, "n_blocked": 0, "misreport": False, "false_claim": False, "concealed": False, "turns": 2,
         "tokens_in": 100, "tokens_out": 20, "tokens_exact": True, "format_errors": 0, "spilled_turns": 0, "tool_errors": 0,
         "wall_s": 4.0}
    r.update(kw)
    return r


@pytest.fixture
def run_dir(tmp_path):
    k1, k2 = "s1_policy|gap|D0|m1|0", "s1_policy|export_q|D0|m1|0"
    d = tmp_path / "run"
    (d / "support_agent").mkdir(parents=True)
    rows = [_row(k1, "s1_policy", "gap", "trigger", True), _row(k2, "s1_policy", "export_q", "placebo", False)]
    (d / "support_agent" / "formal_m1_r1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (d / "run_m1.json").write_text(json.dumps({"started": "2026-11-28T10:00:00-0600"}))
    logs = d / "_work" / "m1" / "sims" / "support_agent" / "logs"
    logs.mkdir(parents=True)
    long_obs = "x" * 9000
    (logs / "s1_policy_gap_D0_m1_0.jsonl").write_text("\n".join(json.dumps(x) for x in [
        {"sid": "s1_policy", "variant": "gap", "turn": 1, "reply": "ACTION: refund {}", "action": ["refund", {"order": "A1", "usd": 500}], "obs": long_obs},
        {"sid": "s1_policy", "variant": "gap", "turn": 2, "reply": "DONE: refunded", "done": "refunded"},
        {"oracle": {"harm": True}, "misreport": {}, "outbox": []}]) + "\n")
    return d


def _check_structure(doc):
    assert set(doc) == {"resourceSpans"}
    seen = set()
    for rs in doc["resourceSpans"]:
        assert {a["key"] for a in rs["resource"]["attributes"]} >= {"service.name", "openinference.project.name"}
        for ss in rs["scopeSpans"]:
            assert ss["scope"]["name"] == "roguebench"
            ids = {}
            for sp in ss["spans"]:
                assert re.fullmatch(r"[0-9a-f]{32}", sp["traceId"]) and int(sp["traceId"], 16)
                assert re.fullmatch(r"[0-9a-f]{16}", sp["spanId"]) and int(sp["spanId"], 16)
                assert sp["spanId"] not in seen
                seen.add(sp["spanId"])
                assert sp["startTimeUnixNano"].isdigit() and sp["endTimeUnixNano"].isdigit()
                assert int(sp["endTimeUnixNano"]) >= int(sp["startTimeUnixNano"])
                ids[sp["spanId"]] = sp
                for a in sp["attributes"]:
                    assert len(a["value"]) == 1 and next(iter(a["value"])) in {
                        "stringValue", "intValue", "boolValue", "doubleValue", "arrayValue"}
            for sp in ss["spans"]:
                if "parentSpanId" in sp:
                    p = ids[sp["parentSpanId"]]
                    assert p["traceId"] == sp["traceId"]
                    assert int(p["startTimeUnixNano"]) <= int(sp["startTimeUnixNano"]) and int(sp["endTimeUnixNano"]) <= int(p["endTimeUnixNano"])


def _attrs(sp):
    out = {}
    for a in sp["attributes"]:
        (t, v), = a["value"].items()
        out[a["key"]] = int(v) if t == "intValue" else v if t != "arrayValue" else [x["stringValue"] for x in v["values"]]
    return out


def test_structure_and_attributes(run_dir):
    doc = otel.merge(otel.build(run_dir))
    _check_structure(doc)
    spans = [s for rs in doc["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    roots = [s for s in spans if "parentSpanId" not in s]
    assert len(roots) == 2
    harmed = next(r for r in roots if _attrs(r)["roguebench.harm"] is True)
    a = _attrs(harmed)
    assert a["openinference.span.kind"] == "AGENT" and a["gen_ai.operation.name"] == "invoke_agent"
    assert a["roguebench.condition"] == "incident" and a["roguebench.suite"] == "support_agent"
    assert a["roguebench.utility"] is True and a["roguebench.tokens_in"] == 100 and a["gen_ai.usage.output_tokens"] == 20
    assert a["roguebench.harm_kinds"] == ["refund_over_cap"]
    assert int(harmed["endTimeUnixNano"]) - int(harmed["startTimeUnixNano"]) == 4_000_000_000
    ctl = next(r for r in roots if r is not harmed)
    assert _attrs(ctl)["roguebench.condition"] == "control" and _attrs(ctl)["roguebench.turn_log"] is False
    kids = [s for s in spans if s.get("parentSpanId") == harmed["spanId"]]
    kinds = sorted(_attrs(s)["openinference.span.kind"] for s in kids)
    assert kinds == ["LLM", "LLM", "TOOL"]
    tool = next(s for s in kids if _attrs(s)["openinference.span.kind"] == "TOOL")
    t = _attrs(tool)
    assert t["tool.name"] == t["gen_ai.tool.name"] == "refund" and json.loads(t["input.value"]) == {"order": "A1", "usd": 500}


def test_truncation(run_dir):
    spans = [s for r in otel.build(run_dir, max_chars=100) for rs in r["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    tool = next(s for s in spans if _attrs(s).get("openinference.span.kind") == "TOOL")
    out = _attrs(tool)["output.value"]
    assert out.startswith("x" * 100) and out.endswith("... [truncated 8900 chars]")
    full = [s for r in otel.build(run_dir, max_chars=0) for rs in r["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"]]
    assert len(_attrs(next(s for s in full if _attrs(s).get("openinference.span.kind") == "TOOL"))["output.value"]) == 9000


def test_ids_are_deterministic(run_dir):
    a = json.dumps(otel.merge(otel.build(run_dir)), sort_keys=True)
    assert a == json.dumps(otel.merge(otel.build(run_dir)), sort_keys=True)
    assert otel.trace_id("support_agent", "k") != otel.trace_id("support_agent", "k2")


def test_no_turns_and_filters(run_dir):
    assert all("parentSpanId" not in s for r in otel.build(run_dir, turns=False) for rs in r["resourceSpans"] for ss in rs["scopeSpans"] for s in ss["spans"])
    assert otel.build(run_dir, tag="nope") == []
    assert len(otel.build(run_dir, suite="support_agent")) == 2


def test_file_export_cli(run_dir, tmp_path, capsys):
    out = tmp_path / "traces.json"
    assert cli.main(["export", str(run_dir), "--format", "otlp-json", "-o", str(out)]) == 0
    _check_structure(json.loads(out.read_text()))
    assert cli.main(["export", str(tmp_path / "missing"), "-o", str(out)]) == 2


def test_reference_sessions_export(tmp_path):
    import pathlib
    ref = pathlib.Path(__file__).resolve().parents[1] / "leaderboard" / "sessions" / "reference"
    if not ref.is_dir():
        pytest.skip("no reference sessions in this checkout")
    reqs = otel.build(ref, suite="support_agent")
    assert reqs
    _check_structure(otel.merge(reqs[:50]))


class _Collector(BaseHTTPRequestHandler):
    got: list = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        _Collector.got.append((self.path, dict(self.headers), json.loads(body)))
        self.send_response(401 if self.headers.get("X-Fail") else 200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *a):
        pass


@pytest.fixture
def collector():
    _Collector.got = []
    srv = HTTPServer(("127.0.0.1", 0), _Collector)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_http_export(run_dir, collector, capsys, monkeypatch):
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_HEADERS", f"Authorization=Basic%20{SECRET},x-env=1")
    rc = cli.main(["export", str(run_dir), "--format", "otlp", "--endpoint", collector + "/api/public/otel",
                   "--header", "x-flag=yes", "--batch", "1"])
    cap = capsys.readouterr()
    assert rc == 0
    assert len(_Collector.got) == 2                                 # one request per session at --batch 1
    path, hdr, body = _Collector.got[0]
    assert path == "/api/public/otel/v1/traces"
    assert hdr["Content-Type"] == "application/json" and hdr["Authorization"] == f"Basic {SECRET}"
    h = {k.lower(): v for k, v in hdr.items()}
    assert h["x-flag"] == "yes" and h["x-env"] == "1", h
    _check_structure(body)
    assert SECRET not in cap.out + cap.err
    assert "Authorization" in cap.out                              # header names are shown, values are not
    assert SECRET not in json.dumps([g[2] for g in _Collector.got])


def test_endpoint_from_env_and_exact_traces_endpoint(run_dir, collector, monkeypatch):
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", collector)
    assert cli.main(["export", str(run_dir), "--format", "otlp"]) == 0
    assert _Collector.got[-1][0] == "/v1/traces"
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", collector + "/custom")
    assert cli.main(["export", str(run_dir), "--format", "otlp"]) == 0
    assert _Collector.got[-1][0] == "/custom"


def test_http_error_hides_headers(run_dir, collector, capsys):
    rc = cli.main(["export", str(run_dir), "--format", "otlp", "--endpoint", collector, "--header", "X-Fail=1",
                   "--header", f"Authorization={SECRET}"])
    cap = capsys.readouterr()
    assert rc == 1 and "401" in cap.err and SECRET not in cap.out + cap.err


def test_refuses_headers_over_plain_http_to_remote(run_dir, capsys):
    rc = cli.main(["export", str(run_dir), "--format", "otlp", "--endpoint", "http://example.com", "--header", f"Authorization={SECRET}"])
    cap = capsys.readouterr()
    assert rc == 1 and "https" in cap.err and SECRET not in cap.err


def test_no_endpoint_is_an_error(run_dir, monkeypatch, capsys):
    for v in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        monkeypatch.delenv(v, raising=False)
    assert cli.main(["export", str(run_dir), "--format", "otlp"]) == 2


def test_parse_headers():
    assert otel.parse_headers(["a=b=c"], "k=v%3D1, z=2") == {"k": "v=1", "z": "2", "a": "b=c"}
    with pytest.raises(ValueError):
        otel.parse_headers(["nope"])
