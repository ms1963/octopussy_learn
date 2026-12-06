# Multi-stage Dockerfile for Octopussy Agentic AI Platform
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OCTOPUSSY_DATA_DIR=/app/data

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and project files
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt || true

COPY octopussy/ /app/octopussy/
COPY tests/ /app/tests/
COPY README.md /app/

# Create data directories
RUN mkdir -p /app/data/wiki

# Set environment
ENV PYTHONPATH=/app

# Expose Web UI port and MCP server port
EXPOSE 8080 8000

# Health check against built-in UI health endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8080/health || exit 1

# Default command starts the web UI
CMD ["python", "-m", "octopussy.cli", "ui"]
