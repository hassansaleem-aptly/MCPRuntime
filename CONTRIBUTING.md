# Contributing to MCPRuntime

Thank you for your interest in contributing to MCPRuntime!

## Development Setup

```bash
git clone https://github.com/hassansaleem-aptly/mcpruntime
cd mcpruntime
uv sync --frozen
```

## Running Tests

```bash
uv run --frozen pytest
uv run --frozen pytest tests/server/mcpserver/test_production_features.py -v
```

## Code Standards

- Type hints required on all public functions
- Docstrings required on all public classes and functions (Google style)
- Line length: 120 chars maximum
- All new features require tests
- All bug fixes require regression tests

## Package Management

Use `uv` only — never `pip install` directly:

```bash
uv add <package>           # add dependency
uv run <tool>              # run a tool
uv lock --upgrade-package  # upgrade a package
```

## Submitting Changes

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make your changes with tests
4. Run the test suite: `uv run --frozen pytest`
5. Submit a pull request

## Issue Templates

Use the issue templates in `.github/ISSUE_TEMPLATE/` when filing bugs or
feature requests. This helps us triage faster.

## Author

MCPRuntime is built and maintained by [Hassan Saleem](https://github.com/hassansaleem-aptly).
