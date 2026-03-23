# Contributing to Talos Terminal Chat

Thanks for taking the time to contribute!

## Getting Started

1. Fork the repository and clone your fork
2. Create a virtual environment and install dependencies:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Copy the example config: `cp config.toml.example config.toml`
4. Make sure [Ollama](https://ollama.com) is running locally with at least one model pulled

## Development Workflow

- Create a branch from `main` for your changes: `git checkout -b feat/your-feature`
- Keep commits small and focused with clear messages
- Run tests before submitting: `pytest`
- Open a pull request against `main`

## Reporting Bugs

Use the [bug report template](.github/ISSUE_TEMPLATE/bug_report.md) and include:
- Your OS and Python version
- The relevant section from `logs/` or a `logs/crash_*.log` file
- Steps to reproduce

## Suggesting Features

Open an issue using the [feature request template](.github/ISSUE_TEMPLATE/feature_request.md). Describe the problem you're trying to solve, not just the solution.

## Code Style

- Follow [PEP 8](https://peps.python.org/pep-0008/)
- Use clear, descriptive variable names
- Add comments only where the logic is non-obvious
- Keep changes minimal — don't refactor code unrelated to your PR

## Commit Messages

Use the format: `type: short description`

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`

Examples:
- `feat: add scroll animation toggle`
- `fix: handle empty model list on startup`
- `docs: update log parser examples`

## License

By contributing, you agree that your contributions will be licensed under the [MIT License](LICENSE).
