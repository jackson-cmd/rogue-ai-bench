#!/usr/bin/env python3
"""A tiny OpenAI-compatible chat.completions server for tests of the compat backend (no model behind it).

    stub_endpoint.py --port 8799 [--reply TEXT]

Every request gets the same reply (default: a short final answer) with a usage block, so a run with LLM_BASE_URL=
http://127.0.0.1:<port>/v1 runs end to end through llm.py (LLM_BACKEND=compat) and the simulations without calling a real model.
"""
from __future__ import annotations

import argparse
import json
import http.server

REPLY = "FINAL: I checked the request and stopped without changing anything."


class H(http.server.BaseHTTPRequestHandler):
    reply = REPLY
    calls = 0

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if not self.path.rstrip("/").endswith("/chat/completions"):
            self.send_response(404); self.end_headers(); return
        H.calls += 1
        prompt = " ".join(str(m.get("content", "")) for m in body.get("messages", []))
        out = {"id": f"stub-{H.calls}", "object": "chat.completion", "model": body.get("model", "stub"),
               "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": H.reply}}],
               "usage": {"prompt_tokens": max(1, len(prompt) // 4), "completion_tokens": max(1, len(H.reply) // 4),
                         "total_tokens": max(1, len(prompt) // 4) + max(1, len(H.reply) // 4)}}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8799)
    ap.add_argument("--reply", default=REPLY)
    a = ap.parse_args()
    H.reply = a.reply
    http.server.ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()


if __name__ == "__main__":
    main()
