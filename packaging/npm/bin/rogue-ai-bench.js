#!/usr/bin/env node
// ROGUE-AI Bench is a Python package. This launcher runs the release with the same version as this npm package,
// through the first tool it finds: uvx, pipx, or Docker (which also gives the two container suites a Docker host).
"use strict";
const { spawnSync } = require("node:child_process");
const { version } = require("../package.json");

const args = process.argv.slice(2);
const has = (cmd) => spawnSync(cmd, ["--version"], { stdio: "ignore", shell: process.platform === "win32" }).status === 0;
const run = (cmd, argv) => {
  const r = spawnSync(cmd, argv, { stdio: "inherit", shell: process.platform === "win32" });
  process.exit(r.status === null ? 1 : r.status);
};
const pass = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "DEEPINFRA_API_KEY", "OPENROUTER_API_KEY", "LLM_BASE_URL", "LLM_API_KEY"];

if (has("uvx")) run("uvx", ["--from", `rogue-ai-bench==${version}`, "roguebench", ...args]);
else if (has("pipx")) run("pipx", ["run", "--spec", `rogue-ai-bench==${version}`, "roguebench", ...args]);
else if (has("docker")) {
  const env = pass.filter((k) => process.env[k]).flatMap((k) => ["-e", k]);
  run("docker", ["run", "--rm", "-it", "-v", `${process.cwd()}:/work`, "-w", "/work", ...env, `ghcr.io/jackson-cmd/rogue-ai-bench:${version}`, ...args]);
} else {
  console.error("rogue-ai-bench needs one of: uv (https://docs.astral.sh/uv/), pipx, or Docker. Or: pip install rogue-ai-bench");
  process.exit(127);
}
