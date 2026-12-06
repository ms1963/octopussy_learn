# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 1.x     | ✅        |
| < 1.0   | ❌        |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, use GitHub's private vulnerability reporting:
**Security → Report a vulnerability** on
<https://github.com/ms1963/octopussy_learn/security/advisories/new>,
or contact the maintainer ([@ms1963](https://github.com/ms1963)) privately.

Please include:

- A description of the issue and its potential impact
- Steps to reproduce (proof of concept, affected command, configuration)
- Affected version / commit and environment (OS, Python version, LLM provider)

You can expect an acknowledgement within a few days. Once the issue is confirmed, a fix will be prepared
and released, and you will be credited unless you prefer to remain anonymous.

## Security notes for operators

Octopussy runs autonomous agents that can call tools, MCP servers, and external LLM APIs. When deploying it:

- Keep API keys and tokens (`OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN`, `EMAIL_PASSWORD`, ...) in
  environment variables or a secrets manager — never commit them to `config.yaml` or JSON config files.
- Do not expose the web dashboard (port `8080`) or the MCP server (port `8000`) to the public internet
  without authentication and TLS in front of them.
- Review the built-in guardrails, RBAC and token budget settings in `config.yaml`
  (see `CONFIGURATION_GUIDE.md`) before enabling tools with file system, shell, or network access.
- Only install skills, extensions and MCP servers from sources you trust.
