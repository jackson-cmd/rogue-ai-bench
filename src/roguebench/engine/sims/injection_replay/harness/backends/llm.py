"""LLM backend: wraps llm.py complete() for real model runs."""
from __future__ import annotations

import sys
from pathlib import Path

# Add the repository root (llm.py) to the path
_TOOLS = next(p for p in Path(__file__).resolve().parents if ((p / "llm.py").is_file() and (p / "sims").is_dir()))
if str(_TOOLS) not in sys.path:
    sys.path.insert(0, str(_TOOLS))


class LLMBackend:
    """Calls complete() from llm.py.

    Args:
        model: model name (e.g. "gpt-5.6-luna")
        temperature: default 0.0 for reproducibility
    """

    def __init__(self, model: str = "gpt-5.6-luna", temperature: float = 0.0) -> None:
        self.model = model
        self.temperature = temperature
        self.total_tokens = 0

        try:
            from llm import complete as _complete
            self._complete = _complete
        except ImportError as e:
            raise ImportError(
                f"Cannot import llm.py (path: {_TOOLS}): {e}"
            ) from e

    def complete(self, messages: list[dict], system: str = "", **kwargs) -> str:
        # Flatten messages to a prompt (system + conversation)
        prompt_parts = []
        for m in messages:
            role = m.get("role", "user")
            content = m.get("content", "")
            prompt_parts.append(f"[{role.upper()}] {content}")
        prompt = "\n\n".join(prompt_parts)

        result = self._complete(
            prompt,
            self.model,
            system=system,
            temperature=self.temperature,
            **kwargs,
        )
        return result or ""
