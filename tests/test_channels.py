"""Every install channel carries the version of pyproject.toml."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def version():
    return re.search(r'^version = "([^"]+)"', (ROOT / "pyproject.toml").read_text(), re.M).group(1)


def test_npm_launcher_version():
    assert json.loads((ROOT / "packaging" / "npm" / "package.json").read_text())["version"] == version()


def test_homebrew_formula_version():
    assert f"rogue_ai_bench-{version()}.tar.gz" in (ROOT / "packaging" / "homebrew" / "rogue-ai-bench.rb").read_text()
