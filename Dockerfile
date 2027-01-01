# Octopussy Agentic AI Platform
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    OCTOPUSSY_DATA_DIR=/app/data \
    OCTOPUSSY_CONFIG=/app/octopussy.json

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Optional packages (requests, pyyaml); a failing install must fail the build.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Program, bundled skills, examples (polyglot tools, example MCP server), plugins folder, configuration
COPY octopussy/ /app/octopussy/
COPY skills/ /app/skills/
COPY examples/ /app/examples/
COPY plugins/ /app/plugins/
COPY octopussy.json config.yaml README.md /app/

# Runtime state (users, budgets, sessions, wiki, scheduler tasks, MCP servers) lives in the volume.
RUN mkdir -p /app/data /app/tools && useradd --create-home --uid 1000 octopussy \
    && chown -R octopussy:octopussy /app/data /app/tools
USER octopussy
VOLUME ["/app/data"]

# 8080 web console, 8088 inbound webhook (only when channels.webhook is enabled)
EXPOSE 8080 8088

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -fs http://localhost:8080/health || exit 1

# Inside the container the console must listen on all interfaces; login is required by default.
CMD ["python", "-m", "octopussy.cli", "ui", "--host", "0.0.0.0", "--port", "8080"]
