#!/usr/bin/env python3
"""Token totals of the paper's five reference models (maintainer script; the result is src/roguebench/data/reference_usage.json).

    python3 tools/build_usage.py            # write reference_usage.json from leaderboard/sessions/reference
    python3 tools/build_usage.py --check    # exit 1 when reference_usage.json is not what the session logs give (the tests run this)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "roguebench" / "data" / "reference_usage.json"
NOTE = ("Measured token counts of the reference sessions (frozen track, all conditions, three repetitions), summed by "
        "roguebench.scoring.usage from leaderboard/sessions/reference. Suites in `not_recorded` write no measured counts.")


def build() -> dict:
    from roguebench import scoring
    return {"note": NOTE, "models": scoring.usage(ROOT / "leaderboard" / "sessions" / "reference")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = json.dumps(build(), indent=1) + "\n"
    if a.check:
        if not OUT.exists() or OUT.read_text() != text:
            print("reference_usage.json is out of date: run python3 tools/build_usage.py")
            return 1
        print("reference_usage.json is up to date")
        return 0
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
