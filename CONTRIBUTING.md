# Contributing to Octopussy

Thank you for your interest in improving **Octopussy**! Contributions of all kinds are welcome:
bug reports, feature ideas, documentation fixes, new tools/skills, LLM provider adapters, and tests.

By participating in this project you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting started

1. Fork the repository and clone your fork:
   ```bash
   git clone https://github.com/<your-user>/octopussy_learn.git
   cd octopussy_learn
   ```
2. Create a virtual environment (Python 3.10 – 3.12) and install the optional dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Verify that the test suite passes before you change anything:
   ```bash
   python3 -m unittest discover -s tests -p "test_*.py"
   ```

## Development workflow

1. Create a feature branch from `main`: `git checkout -b feature/short-description`.
2. Make focused changes. Keep pull requests small and about one topic.
3. Add or update tests in `tests/` for every behavioural change.
4. Update the documentation (`README.md`, `SETUP_GUIDE.md`, `CONFIGURATION_GUIDE.md`) when you change
   user-facing behaviour, CLI commands or configuration keys.
5. Add an entry under **[Unreleased]** in [CHANGELOG.md](CHANGELOG.md).
6. Run the full test suite again and open a pull request using the PR template.

## Coding guidelines

- Follow [PEP 8](https://peps.python.org/pep-0008/) and the settings in `.editorconfig`
  (4 spaces for Python, 2 spaces for JS/CSS/JSON/YAML).
- Octopussy keeps a **zero mandatory third-party dependency** baseline. Core features must keep working
  with the standard library only; optional packages (e.g. `requests`, `pyyaml`) need a graceful fallback.
- Prefer small, composable modules that match the existing package layout
  (`agents/`, `llm/`, `tools/`, `workflows/`, `resilience/`, ...).
- Use type hints and docstrings for public functions and classes.
- Never commit secrets. API keys belong in environment variables (e.g. `OPENROUTER_API_KEY`),
  not in `config.yaml` or JSON config files.
- Never add mocks, simulators or canned answers to `octopussy/`. Test doubles belong in `tests/support/`.
  A feature that cannot reach its real system must fail with a clear error.

## Reporting bugs and requesting features

Please use the GitHub issue templates. For bugs, include your OS, Python version, the LLM provider in use,
the exact command you ran, and the output of `python3 -m octopussy.cli doctor`.

Security issues must **not** be reported in public issues — see [SECURITY.md](SECURITY.md).

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
