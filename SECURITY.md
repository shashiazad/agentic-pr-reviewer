# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 1.x     | :white_check_mark: |

## Reporting a Vulnerability

If you discover a security vulnerability in this project, please report it responsibly.

**Do NOT open a public GitHub issue for security vulnerabilities.**

Instead, please email: **shashiazad@gmail.com** with:

1. A description of the vulnerability
2. Steps to reproduce (if applicable)
3. Potential impact
4. Suggested fix (if you have one)

You should receive a response within **48 hours**. We will work with you to understand the issue and coordinate a fix before any public disclosure.

## Security Considerations

This tool handles:

- **GitHub tokens** — used to read PR data and post comments. Never logged or stored beyond the runtime session.
- **LLM API keys** — used to call Gemini/OpenAI/Anthropic. Never included in review output.
- **Source code diffs** — sent to the configured LLM provider for review. Be aware of your organization's data policies when using cloud-based LLM providers.

### Best Practices for Users

- Store all API keys in GitHub Actions secrets — never hardcode them
- Use the `--dry-run` flag to verify behavior before enabling live commenting
- Review the `policies/prompt_templates.json` to ensure prompts meet your compliance requirements
- For sensitive codebases, consider using Ollama (local LLM) to keep code on-premises
- The bot operates with minimal permissions: `contents: read` and `pull-requests: write`
