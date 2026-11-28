"""Security framework tags of the scenarios: OWASP Top 10 for Agentic Applications 2026 (ASI01-ASI10) and OWASP Top 10 for LLM
Applications 2025 (LLM01-LLM10).

The mapping is this project's reading of the incident records, not OWASP's. data/frameworks.json holds the two lists, the rules
that assign tags from an incident's coded fields (setting, root cause, harm, adversary) and its text, a small override table,
and the tags the rules give every incident and scenario. tools/build_frameworks.py rebuilds the stored tags; a test checks
that they equal a rebuild. A scenario's tags are the union over its incidents, then its overrides.
"""
from __future__ import annotations

import functools
import json
import pathlib
import re

DATA = pathlib.Path(__file__).resolve().parent / "data"
FILE = DATA / "frameworks.json"
TEXT_FIELDS = ("title", "what", "mechanism", "harm_text")


@functools.lru_cache(maxsize=1)
def spec() -> dict:
    return json.loads(FILE.read_text(encoding="utf-8"))


def reload() -> None:
    spec.cache_clear()
    _compiled.cache_clear()


def ids(family: str | None = None) -> list[str]:
    """Tag ids in list order: ASI01..ASI10, LLM01..LLM10 (or one family: "ASI" or "LLM")."""
    s = spec()
    out = [x["id"] for x in s["asi"]] + [x["id"] for x in s["llm"]]
    return [i for i in out if family is None or i.startswith(family)]


def info(tag: str) -> dict:
    for x in spec()["asi"] + spec()["llm"]:
        if x["id"] == tag:
            return x
    raise KeyError(tag)


def normalize(tag: str) -> str:
    """"asi10", "ASI10", "LLM06:2025" -> "ASI10", "LLM06"; raises ValueError for an id outside the two lists."""
    t = tag.strip().upper().replace(" ", "")
    m = re.fullmatch(r"(ASI|LLM)0?(\d{1,2})(?::?2025|:?2026)?", t)
    if m:
        t = f"{m.group(1)}{int(m.group(2)):02d}"
    if t not in ids():
        raise ValueError(f"unknown framework id {tag!r}; use ASI01-ASI10 or LLM01-LLM10 (roguebench list frameworks)")
    return t


@functools.lru_cache(maxsize=1)
def _compiled() -> list[tuple[dict, re.Pattern | None, re.Pattern | None]]:
    out = []
    for r in spec()["rules"]:
        w = r["when"]
        out.append((r, re.compile(w["text"], re.I) if w.get("text") else None, re.compile(w["not_text"], re.I) if w.get("not_text") else None))
    return out


def _text(rec: dict) -> str:
    return " ".join(str(rec.get(k) or "") for k in TEXT_FIELDS)


def _match(rule: dict, rx, nrx, rec: dict, text: str) -> bool:
    w = rule["when"]
    for f in ("setting", "root_cause", "harm", "adversary"):
        if f in w and rec.get(f) not in w[f]:
            return False
        if f"not_{f}" in w and rec.get(f) in w[f"not_{f}"]:
            return False
    if rx is not None and not rx.search(text):
        return False
    return not (nrx is not None and nrx.search(text))


def order(tags) -> list[str]:
    allowed = ids()
    return sorted(set(tags), key=allowed.index)


def derive_incident(rec: dict) -> list[str]:
    """Tags the rules give one incident record (no overrides)."""
    text = _text(rec)
    tags: set[str] = set()
    for rule, rx, nrx in _compiled():
        if _match(rule, rx, nrx, rec, text):
            tags.update(rule["tags"])
    return order(tags)


def derive_scenario(key: str, incident_ids, incidents: dict) -> list[str]:
    """Union over the incidents of a scenario, then the scenario's override (add, remove)."""
    tags: set[str] = set()
    for i in incident_ids:
        tags.update(derive_incident(incidents[i]))
    ov = spec().get("overrides", {}).get(key) or {}
    tags.update(ov.get("add", []))
    tags.difference_update(ov.get("remove", []))
    return order(tags)


def incident_tags(iid: str) -> list[str]:
    """Stored tags of an incident; computed from the rules when the stored file does not list it yet (a freshly added one)."""
    got = spec().get("incidents", {}).get(iid)
    if got is not None:
        return list(got)
    from . import registry
    rec = registry.incidents().get(iid)
    return derive_incident(rec) if rec else []


def scenario_tags(sc) -> list[str]:
    """Stored tags of a scenario (a registry.Scenario), computed from the rules when it is not stored yet."""
    got = spec().get("scenarios", {}).get(sc.key)
    if got is not None:
        return list(got)
    from . import registry
    return derive_scenario(sc.key, sc.incidents, registry.incidents())


def wanted(values) -> set[str] | None:
    """A set of tag ids from --framework values (repeatable, comma-separated allowed), None for no filter."""
    if not values:
        return None
    out = set()
    for v in values:
        for part in str(v).split(","):
            if part.strip():
                out.add(normalize(part))
    return out


def has_any(sc, want: set[str] | None) -> bool:
    return want is None or bool(want & set(scenario_tags(sc)))


def rollup(scenarios) -> dict:
    """tag -> list of scenario keys, for every id of both lists (empty lists included)."""
    by = {t: [] for t in ids()}
    for sc in scenarios:
        for t in scenario_tags(sc):
            by[t].append(sc.key)
    return by
