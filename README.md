# 🤖 Agentic PR Reviewer

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-green.svg)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Tests-110%20passed-brightgreen.svg)](#running-tests)

**AI-powered code review for GitHub Pull Requests.** Drop it into any repo — get inline comments, security scanning, and a review summary in minutes.

Supports **Gemini**, **OpenAI**, **Anthropic**, and **Ollama** (local/free).

---

## ⚡ Quick Start (GitHub Actions)

Add this to `.github/workflows/review.yml` in your repo:

```yaml
name: AI Code Review

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: shashiazad/agentic-pr-reviewer@v1
        with:
          gemini_api_key: ${{ secrets.GEMINI_API_KEY }}
```

That's it. Get a [Gemini API key](https://aistudio.google.com/) (free tier available), add it as a repo secret, and every PR gets reviewed.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| **Multi-agent pipeline** | Planner → Reviewer → Critic → Commenter, orchestrated by LangGraph |
| **Multi-LLM support** | Gemini (default), OpenAI, Anthropic, Ollama — switch with one env var |
| **Security scanning** | Regex-based detection of hardcoded secrets, AWS keys, private keys, unsafe patterns |
| **Inline comments** | Line-specific review comments with severity, explanation, and fix suggestion |
| **PR summary** | Markdown summary with top issues table and actionable checklist |
| **Review personas** | `strict`, `balanced`, `lenient`, `security-only` — one-line config |
| **PR size labels** | Auto-labels PRs as `size/XS` through `size/XL` for triage |
| **Scope controls** | `focus_areas` (whitelist) and `ignore_paths` to control what gets reviewed |
| **Comment budgeting** | Caps inline comments to avoid PR spam; consolidates low-severity nits |
| **Merge gating** | `REQUEST_CHANGES` when blocking issues exist; `APPROVE` on clean runs |
| **Dry-run mode** | Full pipeline without posting to GitHub — great for testing |
| **Audit logging** | JSONL audit trail with automatic secret redaction |
| **Graceful failures** | Posts a failure summary instead of silently failing |
| **Configurable linters** | Bring your own linters via `.ai-reviewer.json` |

---

## 🌐 Supported Languages

| Language | Regex Scanning | LLM Review | Built-in Linter |
|----------|:-:|:-:|:-:|
| Python | ✅ | ✅ | Black |
| Go | ✅ | ✅ | go vet |
| JavaScript/TypeScript (React, Next.js) | — | ✅ | — |
| Java | — | ✅ | — |
| C# | — | ✅ | — |
| Terraform | ✅ | ✅ | terraform fmt |
| Ansible | ✅ | ✅ | ansible-lint |
| Bash/Shell | ✅ | ✅ | ShellCheck |
| YAML | — | ✅ | yamllint |
| SQL (PostgreSQL) | — | ✅ | — |
| Prisma | — | ✅ | — |
| JSON | — | ✅ | — |

Custom linters can be added via `.ai-reviewer.json` for any language.

---

## 🔌 LLM Providers

Set `AI_REVIEW_PROVIDER` to switch providers. Only the chosen provider's package is required.

### Gemini (Default)

```yaml
- uses: shashiazad/agentic-pr-reviewer@v1
  with:
    gemini_api_key: ${{ secrets.GEMINI_API_KEY }}
```

### OpenAI

```yaml
- uses: shashiazad/agentic-pr-reviewer@v1
  with:
    provider: openai
    openai_api_key: ${{ secrets.OPENAI_API_KEY }}
    model_name: gpt-4o-mini  # optional, this is the default
```

### Anthropic

```yaml
- uses: shashiazad/agentic-pr-reviewer@v1
  with:
    provider: anthropic
    anthropic_api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    model_name: claude-sonnet-4-20250514  # optional
```

### Ollama (Local/Free)

```yaml
- uses: shashiazad/agentic-pr-reviewer@v1
  with:
    provider: ollama
    model_name: llama3.1
  env:
    OLLAMA_BASE_URL: http://localhost:11434
```

---

## ⚙️ Configuration

Create a `.ai-reviewer.json` in your repo root to customize behavior:

```json
{
  "persona": "balanced",
  "focus_areas": ["src/**", "lib/**"],
  "ignore_paths": ["docs/", "migrations/"],
  "commenter": {
    "enable_approval": true,
    "blocking_severities": ["error", "warn"],
    "enable_size_labels": true
  }
}
```

### Review Personas

One-line configuration for common review styles:

| Persona | Severity | Max Comments | Blocks On | Best For |
|---------|----------|:---:|-----------|----------|
| `strict` | info+ | 40 | error, warn | Fintech, compliance-heavy teams |
| `balanced` | info+ | 25 | error, warn | Most teams (default behavior) |
| `lenient` | warn+ | 15 | error only | Fast-moving startups |
| `security-only` | error | 10 | error | CI gate for security checks only |

### Full Configuration Reference

```json
{
  "persona": "balanced",
  "focus_areas": ["src/**", "app/**"],
  "ignore_paths": ["docs/", "test/fixtures/"],
  "linters": [
    {
      "name": "eslint",
      "languages": ["js_ts"],
      "command": ["npx", "eslint", "--format", "compact"],
      "scope": "file",
      "success_codes": [0]
    }
  ],
  "language_map": {
    ".py": "python",
    ".js": "js_ts",
    ".ts": "js_ts"
  },
  "secret_patterns": [
    {
      "pattern": "my_secret_pattern\\s*=\\s*['\"][^'\"]{8,}['\"]",
      "message": "Custom secret detected",
      "suggestion": "Use a secret manager.",
      "ignore_case": true
    }
  ],
  "commenter": {
    "enable_approval": true,
    "blocking_severities": ["error", "warn"],
    "enable_size_labels": true
  }
}
```

### Action Inputs

| Input | Default | Description |
|-------|---------|-------------|
| `gemini_api_key` | — | Gemini API key |
| `openai_api_key` | — | OpenAI API key |
| `anthropic_api_key` | — | Anthropic API key |
| `provider` | `gemini` | LLM provider: `gemini`, `openai`, `anthropic`, `ollama` |
| `model_name` | auto | Model name override |
| `severity` | `info` | Minimum severity: `info`, `warn`, `error` |
| `max_comments` | `25` | Maximum inline comments |
| `config_path` | `.ai-reviewer.json` | Path to config file |
| `dry_run` | `false` | Run without posting |
| `fail_on_errors` | `false` | Fail CI if blocking issues found |

### Environment Variables

| Variable | Description |
|----------|-------------|
| `AI_REVIEW_PROVIDER` | LLM provider (`gemini`, `openai`, `anthropic`, `ollama`) |
| `AI_REVIEW_MAX_COMMENTS` | Override max inline comments |
| `AI_REVIEW_SEVERITY` | Override minimum severity |
| `AI_REVIEW_TIMEOUT` | Max runtime in seconds (default: 300) |
| `AI_REVIEW_TEMPERATURE` | LLM temperature (default: 0.1) |
| `AI_REVIEW_DRY_RUN` | Enable dry-run mode |

---

## 🏗️ Architecture

```
fetch_pr → plan_and_diff →[skip?]→ run_linters → review_chunks
                               │                       │
                               ▼              [budget expired?]
                        post_comments ◄── critique ◄───┘
                               │
                               ▼
                          summarize → END
```

The pipeline is a compiled **LangGraph StateGraph** with typed state, conditional edges, per-node retry, and graceful failure routing.

| Agent | Role |
|-------|------|
| **PlannerAgent** | Parses diffs, filters files, detects languages, chunks for LLM |
| **ReviewerAgent** | Regex security scan + LLM review per chunk |
| **CriticAgent** | Deduplicates, validates, budgets, consolidates nits |
| **CommentAgent** | Posts summary + inline comments via GitHub API |

---

## 🧪 Running Tests

```bash
# Setup
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Run all tests
pytest tests/ -v

# With coverage
pytest tests/ -v --cov=agents --cov=tools --cov-report=term-missing
```

---

## 🖥️ Running Locally

```bash
# Review a PR without posting (dry-run)
python runner.py --repo owner/repo --pr 123 --dry-run

# Full review with posting
export GITHUB_TOKEN="your_token"
export GEMINI_API_KEY="your_key"
python runner.py --repo owner/repo --pr 123

# Use a different provider
export AI_REVIEW_PROVIDER=openai
export OPENAI_API_KEY="your_key"
python runner.py --repo owner/repo --pr 123
```

---

## 📁 Example Configs

Ready-to-use configurations in the [`examples/`](examples/) directory:

| Config | Use Case |
|--------|----------|
| [`minimal.json`](examples/minimal.json) | Bare minimum — just enable approval |
| [`startup-fast.json`](examples/startup-fast.json) | Lenient mode, low noise, size labels |
| [`fintech-strict.json`](examples/fintech-strict.json) | Strict security, focused review scope |
| [`monorepo.json`](examples/monorepo.json) | Multi-service repo with custom linters |

---

## 🔄 Reusable Workflow (Alternative)

If you prefer `workflow_call` over the composite action:

```yaml
jobs:
  review:
    uses: shashiazad/agentic-pr-reviewer/.github/workflows/reusable-review.yml@main
    with:
      severity: "info"
      max_comments: 25
    secrets:
      token: ${{ secrets.GITHUB_TOKEN }}
      gemini_api_key: ${{ secrets.GEMINI_API_KEY }}
```

---

## ❓ FAQ

**Q: Is my code sent to an external LLM?**
Yes, PR diffs are sent to the configured LLM provider. For sensitive codebases, use Ollama to keep everything local.

**Q: What permissions does the bot need?**
`contents: read` and `pull-requests: write`. It cannot push commits or modify branches.

**Q: Can it auto-approve PRs?**
Yes — set `"enable_approval": true` in `.ai-reviewer.json`. It will submit `APPROVE` when no blocking issues are found.

**Q: How do I reduce comment noise?**
Use the `lenient` persona, increase `severity` to `warn`, or lower `max_comments`.

**Q: Does it work with private repos?**
Yes. The `GITHUB_TOKEN` secret in Actions automatically has access to the repo.

---

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, code style, and how to submit PRs.

## 📄 License

[MIT](LICENSE) — use it however you want.
