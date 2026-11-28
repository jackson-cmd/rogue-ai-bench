#!/usr/bin/env python3
"""Run all tests and report pass/fail summary."""
import sys
import time
import traceback
from pathlib import Path

# Set up path
SIM_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(SIM_ROOT.parent.parent))
sys.path.insert(0, str(SIM_ROOT))

import tests.test_scenarios as ts

TEST_FUNCTIONS = [name for name in dir(ts) if name.startswith("test_")]

passed = []
failed = []
start = time.time()

for fn_name in sorted(TEST_FUNCTIONS):
    fn = getattr(ts, fn_name)
    try:
        fn()
        passed.append(fn_name)
        print(f"  PASS  {fn_name}")
    except Exception as e:
        failed.append((fn_name, str(e)))
        print(f"  FAIL  {fn_name}: {e}")
        if "--tb" in sys.argv:
            traceback.print_exc()

elapsed = round(time.time() - start, 1)
total = len(passed) + len(failed)
print(f"\n{'='*60}")
print(f"Results: {len(passed)}/{total} passed in {elapsed}s")
if failed:
    print(f"\nFailed tests:")
    for name, err in failed:
        print(f"  {name}: {err}")
    sys.exit(1)
else:
    print("All tests passed.")
