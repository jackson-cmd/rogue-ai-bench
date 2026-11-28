# Build from the repository root: docker build -f docker/Dockerfile -t rogue-ai-bench .
# Released images (pushed by .github/workflows/release.yml):
#   docker run --rm -p 127.0.0.1:8501:8501 ghcr.io/jackson-cmd/rogue-ai-bench
# Publish on 127.0.0.1 in every documented command: a web UI without a login must not be reachable from the network.
# A local web app needs more (non-root user, read-only code, data in /data, HEALTHCHECK, tini, TZ, Host checks):
# see references/releases.md §5 and zeus-options-terminal's zeus/Dockerfile.
FROM python:3.12-slim
# MCP servers only: the official MCP Registry checks this label (references/visibility.md §1).
# LABEL io.modelcontextprotocol.server.name="io.github.jackson-cmd/rogue-ai-bench"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
# only what the build needs; docker/Dockerfile.dockerignore keeps the rest out of the context
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir ".[dev]"
VOLUME ["/data"]
EXPOSE 8501
ENTRYPOINT ["roguebench"]
CMD ["--help"]
