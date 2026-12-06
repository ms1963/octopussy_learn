# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- GitHub Actions CI workflow: unit tests on Python 3.10–3.12, stdlib-only job (smoke test + full test suite without `requests`/`pyyaml`), Docker image build.

### Fixed
- Two LLM provider tests (`test_llm_providers_coverage`, `test_llm_providers_comprehensive`) failed when `requests` was not installed; they now patch the HTTP client actually used by each provider module, so they pass with or without `requests`.

## [1.0.0] - 2026-12-06

First public release of the Octopussy Agentic AI Platform on GitHub
(the Python package reports internal version `1.1.0` in `octopussy/__init__.py`).

### Added

- **Dual-process routing:** Jev System-1 reflex engine for sub-millisecond intent routing plus
  System-2 LLM deliberation.
- **Agents:** ReAct, Plan-and-Execute, Reflection and Judge agents.
- **Multi-agent workflows:** Pipeline, Blackboard, Coordinator-Workers and hierarchical Tree patterns.
- **LLM layer:** Ollama, OpenRouter and a universal OpenAI-/Anthropic-compatible adapter, primary/fallback
  failover, local simulation fallback, multimodal attachments, and the interactive `configure-llm` wizard
  with 13 example provider configurations in `examples/llm_configs/`.
- **Memory:** working memory, episodic memory, persistent sessions and the Karpathy-style Markdown wiki.
- **Model Context Protocol (MCP):** client and server implementation.
- **Tools & skills:** built-in tool registry and AgentSkills specification/registry, extension manager.
- **Resilience:** circuit breakers, exponential backoff, rate limiters and sagas.
- **Security:** RBAC, prompt guardrails and token budgets.
- **Channels & scheduling:** Telegram and e-mail adapters, channel gateway, scheduler with recurring patterns.
- **Self-healing doctor:** `doctor` and `self-diagnose` CLI commands.
- **Web dashboard:** cybernetic web UI (`python3 -m octopussy.cli ui`, default port 8080).
- **Deployment:** Dockerfile, `docker-compose.yml` and GPU-enabled `docker-compose.gpu.yml`.
- **Documentation:** `README.md`, `SETUP_GUIDE.md` and `CONFIGURATION_GUIDE.md`.
- **Tests:** 92 unit and integration tests (`python3 -m unittest discover -s tests -p "test_*.py"`).
- Repository files: MIT `LICENSE`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md`, `SECURITY.md`,
  `.gitignore`, `.editorconfig`, issue and pull request templates.

[Unreleased]: https://github.com/ms1963/octopussy_learn/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/ms1963/octopussy_learn/releases/tag/v1.0.0
