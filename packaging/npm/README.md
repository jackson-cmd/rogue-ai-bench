# rogue-ai-bench (npm launcher)

ROGUE-AI Bench is a Python benchmark of real rogue-AI incidents. This package lets you run it with `npx`:

```bash
npx rogue-ai-bench list
npx rogue-ai-bench run --model gpt-5.6-luna --suite support_agent --reps 1
```

It starts the Python release of the same version through `uvx`, `pipx` or Docker, whichever it finds first. Documentation: https://jackson-cmd.github.io/rogue-ai-bench/
