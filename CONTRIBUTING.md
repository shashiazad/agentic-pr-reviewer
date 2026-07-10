# Contributing to Agentic PR Reviewer

Thanks for your interest in contributing! This guide will help you get started.

## Getting Started

### Prerequisites

- Python 3.11+
- A GitHub account
- (Optional) A Gemini API key from [Google AI Studio](https://aistudio.google.com/)

### Development Setup

```bash
# Clone the repo
git clone https://github.com/shashiazad/agentic-pr-reviewer.git
cd agentic-pr-reviewer

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# (Optional) Install additional LLM providers
pip install -r requirements-providers.txt

# Run the test suite
pytest tests/ -v
```

### Environment Variables

Copy the example env file and fill in your keys:

```bash
cp model/.env.example .env
```

Required for running reviews:
- `GITHUB_TOKEN` — GitHub personal access token
- `GEMINI_API_KEY` — Google Gemini API key (or equivalent for your provider)

## How to Contribute

### Reporting Bugs

1. Check if the issue already exists in [GitHub Issues](https://github.com/shashiazad/agentic-pr-reviewer/issues)
2. Use the **Bug Report** template when creating a new issue
3. Include: Python version, provider used, error logs, and steps to reproduce

### Suggesting Features

1. Open a **Feature Request** issue
2. Describe the use case and why it would benefit the community
3. If possible, sketch out a proposed API/config change

### Submitting Pull Requests

1. Fork the repo and create a feature branch from `main`
2. Make your changes in small, focused commits
3. Add or update tests for any new functionality
4. Run the full test suite: `pytest tests/ -v`
5. Run the linter: `ruff check .`
6. Submit a PR with a clear description of what changed and why

## Code Style

- **Python**: Follow PEP 8. We use `ruff` for linting.
- **Commits**: Use clear, descriptive commit messages. Prefix with the area of change:
  - `feat: add Ollama provider support`
  - `fix: handle empty diff in planner`
  - `test: add critic deduplication tests`
  - `docs: update README quick start`
- **Type hints**: Use type annotations on all public function signatures.
- **Docstrings**: Required for all public classes and functions (Google style).

## Project Structure

```
├── agents/          # LangGraph pipeline agents (planner, reviewer, critic, commenter)
├── configs/         # Agent policy configuration
├── policies/        # Prompt templates and review rubrics
├── tools/           # Shared utilities (GitHub client, LLM client, diff parser, linters)
├── scripts/         # Legacy script pipeline
├── tests/           # Test suite
├── examples/        # Example .ai-reviewer.json configs
├── runner.py        # CLI entrypoint
└── action.yml       # GitHub composite action
```

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ -v --cov=agents --cov=tools --cov-report=term-missing

# Run a specific test file
pytest tests/test_critic.py -v
```

## Adding a New LLM Provider

1. Add the LangChain integration package to `requirements-providers.txt`
2. Add a new provider case in `tools/llm_client.py` → `_get_model()`
3. Document the required env vars in the README
4. Add a test in `tests/test_llm_client.py`

## Questions?

Open a [Discussion](https://github.com/shashiazad/agentic-pr-reviewer/discussions) or reach out in Issues. We're happy to help!
