# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-07-10

### Added

- **Multi-agent LangGraph pipeline**: Planner → Reviewer → Critic → Commenter with typed state and conditional edges
- **Multi-LLM provider support**: Gemini (default), OpenAI, Anthropic, and Ollama (local)
- **GitHub composite action** (`action.yml`) for one-step CI integration
- **Deterministic security scanning**: Regex-based secret detection and unsafe pattern matching for Python, Go, Terraform, Bash, Ansible
- **LLM-powered code review**: Per-chunk review with strict JSON output contracts and anti-hallucination prompts
- **Review personas**: `strict`, `balanced`, `lenient`, `security-only` presets
- **PR size auto-labeling**: Automatically applies `size/XS` through `size/XL` labels
- **Review scope controls**: `focus_areas` (whitelist) and `ignore_paths` for fine-grained file filtering
- **Critic agent**: Deduplication, severity filtering, comment budgeting, nit consolidation, contradiction detection
- **Idempotent summary comments**: Updates existing bot comments instead of creating duplicates
- **Batch review API**: Posts all inline comments in a single GitHub review for efficiency
- **Review event control**: Configurable `APPROVE`, `COMMENT`, or `REQUEST_CHANGES` behavior
- **Configurable linters**: Dynamic linter configuration via `.ai-reviewer.json`
- **Built-in linter support**: Terraform, Ansible, YAML, Python (Black), Shell (ShellCheck), Go (vet)
- **Graceful failure handling**: Posts failure summaries instead of silently failing
- **Audit logging**: JSONL audit log with secret redaction
- **Dry-run mode**: Full pipeline execution without posting to GitHub
- **Language-specific rubrics**: Detailed review guidelines for Go, Python, JS/TS, Java, C#, SQL, YAML, Terraform, Ansible, Bash
- **Example configurations**: Starter configs for minimal, startup, fintech, and monorepo setups
- **Test suite**: Comprehensive pytest tests for all core modules
- **Reusable GitHub Actions workflow**: For teams preferring `workflow_call` integration

### Security

- All API keys validated at startup; never logged or included in review output
- Secret patterns redacted in all log output
- Minimal GitHub permissions: `contents: read`, `pull-requests: write`
- Private key, AWS key, GitHub PAT, and Bearer token detection built-in
