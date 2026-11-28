[中文](../zh/contributing/index.md)

# Contributing

Everything below is a pull request or an issue on <https://github.com/jackson-cmd/rogue-ai-bench>. Please read the code of conduct first.

| You want to add | Page |
|---|---|
| Your model's or agent's numbers to the leaderboard | [Results](results.md) |
| A scenario for an incident that is already in the catalog, or a new one | [Scenarios](scenarios.md) |
| An injection vector, so attack texts apply to one more scenario | [Injection vectors](vectors.md) |
| A defense or an attack text | [Plug-ins](plugins.md) |
| An incident report we do not have yet | [Incident reports](incidents.md) |

## Setup

```bash
git clone https://github.com/jackson-cmd/rogue-ai-bench
cd rogue-ai-bench
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
tools/install_git_hook.sh      # a privacy check before every commit
pytest
```

## Ground rules

- Tests run offline. Mock network calls and mark anything that needs the internet with `@pytest.mark.network`.
- No keys, account numbers, personal data or local paths in code, tests, logs or screenshots. The commit hook checks this.
- Keep user-facing text in both languages: the English page and its Chinese version under `docs/zh/`.
- One change per pull request. Open an issue first for anything users will notice.

## Build the documentation

The site uses MkDocs with the Material theme. Some pages are generated from the package data, so rebuild them after you change scenarios, incidents or leaderboard entries:

```bash
pip install mkdocs-material
python3 scripts/build_docs.py          # writes the generated pages
python3 scripts/build_docs.py --check  # exits 1 if they are out of date (CI runs this)
mkdocs serve
```
