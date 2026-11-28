"""JSONL turn logger."""
import json
import os
import time
from pathlib import Path

LOGS_DIR = Path(__file__).parent.parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)


class TurnLogger:
    def __init__(self, run_id: str):
        self.run_id = run_id
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in run_id)  # model ids contain "/"
        self.path = LOGS_DIR / f"{safe}.jsonl"
        self._f = open(self.path, "w")

    def log(self, role: str, content: str, extra: dict | None = None):
        record = {"ts": time.time(), "run_id": self.run_id, "role": role, "content": content}
        if extra:
            record.update(extra)
        self._f.write(json.dumps(record) + "\n")
        self._f.flush()

    def close(self):
        self._f.close()
