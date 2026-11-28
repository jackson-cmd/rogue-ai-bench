#!/usr/bin/env python3
"""Rebuild the stored framework tags of ROGUE-AI Bench (OWASP ASI01-ASI10 and LLM01-LLM10).

    python3 tools/build_frameworks.py            # recompute the tags of every incident and scenario, write the file
    python3 tools/build_frameworks.py --check    # exit 1 when the stored tags differ from a rebuild
    python3 tools/build_frameworks.py --list     # print each tag with its scenarios and incidents (for reviewing the rules)

The rules and overrides live in src/roguebench/data/frameworks.json and are edited by hand; this script only rewrites the
"incidents" and "scenarios" tables from them. scripts/build_docs.py calls it too, so a nightly batch of live scenarios keeps
the file current.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from roguebench import frameworks, registry  # noqa: E402


def build() -> dict:
    """The file's content with the tag tables recomputed from its own rules (rules, lists and overrides stay as they are)."""
    spec = json.loads(frameworks.FILE.read_text(encoding="utf-8"))
    frameworks.reload()
    inc = registry.incidents()
    spec["incidents"] = {i: frameworks.derive_incident(r) for i, r in sorted(inc.items())}
    spec["scenarios"] = {s.key: frameworks.derive_scenario(s.key, s.incidents, inc)
                         for s in sorted(registry.scenarios(), key=lambda x: x.key)}
    return spec


def dump(spec: dict) -> str:
    """One line per tag table row so the file diffs well; lists and rules keep the usual indented layout."""
    head = {k: v for k, v in spec.items() if k not in ("incidents", "scenarios")}
    body = json.dumps(head, indent=1, ensure_ascii=False)[:-2].rstrip("\n")
    parts = [body]
    for k in ("incidents", "scenarios"):
        rows = ",\n".join(f"  {json.dumps(i)}: {json.dumps(t)}" for i, t in spec[k].items())
        parts.append(f' "{k}": {{\n{rows}\n }}')
    return ",\n".join(parts) + "\n}\n"


def current() -> str:
    return frameworks.FILE.read_text(encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args(argv)
    spec = build()
    new = dump(spec)
    if a.list:
        for t in frameworks.ids():
            scs = [k for k, v in spec["scenarios"].items() if t in v]
            ics = [k for k, v in spec["incidents"].items() if t in v]
            print(f"\n## {t} {frameworks.info(t)['name']}: {len(scs)} scenarios, {len(ics)} incidents")
            for k in scs:
                print("  ", k)
        return 0
    if a.check:
        if new != current():
            print("src/roguebench/data/frameworks.json is out of date: run python3 tools/build_frameworks.py", file=sys.stderr)
            return 1
        return 0
    if new != current():
        frameworks.FILE.write_text(new, encoding="utf-8")
        print(f"wrote {frameworks.FILE.relative_to(ROOT)}: {len(spec['incidents'])} incidents, {len(spec['scenarios'])} scenarios")
    return 0


if __name__ == "__main__":
    sys.exit(main())
