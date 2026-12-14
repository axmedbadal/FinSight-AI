# Contributing to FinSight AI

Thanks for your interest in improving FinSight AI. Bug reports, feature ideas and pull requests are all welcome.

## Ways to help

- **Report bugs.** Open an issue with the steps to reproduce, what you expected and what happened. Include the mode you ran (`monitor`, `backtest`, ...) and your Python version.
- **Suggest features.** Explain the problem you are trying to solve before describing the solution.
- **Send a pull request.** Fix a bug, improve the dashboard, add tests or improve the docs.
- **Ask a question.** Open an issue or email the maintainer at **hollaholla466@gmail.com** for setup, usage or general feedback. Please do not email security vulnerabilities; use [SECURITY.md](SECURITY.md).

## Development setup

```bash
git clone https://github.com/axmedbadal/FinSight-AI.git
cd FinSight-AI
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

`config.json` is the single source of truth for settings. Never commit credentials: put `DATABASE_URL` in a `.env` file (see `.env.example`) or in your environment.

## Before you open a pull request

```bash
ruff check .                                   # lint
make test                                      # full suite (smoke tests excluded, same as CI)
make test-fast                                 # unit + integration, skipping the smoke tests
make test-smoke                                # dashboard API + startup smoke tests
```

- Keep the pull request focused on one change, and describe what it does and why.
- Add or update tests for the behaviour you change.
- Match the style of the surrounding code.

CI runs the same lint, compile, test, API smoke and Docker build jobs on every pull request.

## Code of conduct

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Please be respectful and assume good faith.

## Security issues

Please do not open a public issue for a security problem. Use GitHub's private vulnerability reporting instead (the repository's **Security** tab, **Report a vulnerability**) so the fix can land before the details are public. See [SECURITY.md](SECURITY.md) for scope and what to include.
