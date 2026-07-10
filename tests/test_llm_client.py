"""Tests for tools/llm_client.py — JSON extraction, validation, provider routing."""

import pytest

from tools.llm_client import (
    extract_json_array,
    validate_issue,
    validate_issues,
    LLMClient,
    SUPPORTED_PROVIDERS,
)


# ---------------------------------------------------------------------------
# extract_json_array
# ---------------------------------------------------------------------------


class TestExtractJsonArray:
    def test_plain_json(self):
        text = '[{"file": "a.py", "line": 1}]'
        result = extract_json_array(text)
        assert len(result) == 1
        assert result[0]["file"] == "a.py"

    def test_markdown_fenced(self):
        text = '```json\n[{"file": "a.py", "line": 1}]\n```'
        result = extract_json_array(text)
        assert len(result) == 1

    def test_with_surrounding_text(self):
        text = 'Here are the issues:\n[{"file": "a.py", "line": 1}]\nEnd.'
        result = extract_json_array(text)
        assert len(result) == 1

    def test_empty_array(self):
        result = extract_json_array("[]")
        assert result == []

    def test_no_array(self):
        result = extract_json_array("No issues found.")
        assert result == []

    def test_invalid_json(self):
        result = extract_json_array("[{bad json}]")
        assert result == []

    def test_object_not_array(self):
        result = extract_json_array('{"file": "a.py"}')
        assert result == []


# ---------------------------------------------------------------------------
# validate_issue
# ---------------------------------------------------------------------------


class TestValidateIssue:
    def test_valid_issue(self):
        issue = {
            "file": "a.py",
            "line": 10,
            "severity": "warn",
            "message": "Something is wrong",
        }
        assert validate_issue(issue) is True

    def test_missing_file(self):
        issue = {"line": 10, "severity": "warn", "message": "msg"}
        assert validate_issue(issue) is False

    def test_missing_line(self):
        issue = {"file": "a.py", "severity": "warn", "message": "msg"}
        assert validate_issue(issue) is False

    def test_non_int_line(self):
        issue = {"file": "a.py", "line": "10", "severity": "warn", "message": "msg"}
        assert validate_issue(issue) is False

    def test_invalid_severity(self):
        issue = {"file": "a.py", "line": 10, "severity": "critical", "message": "msg"}
        assert validate_issue(issue) is False

    def test_empty_message(self):
        issue = {"file": "a.py", "line": 10, "severity": "info", "message": ""}
        assert validate_issue(issue) is False

    def test_whitespace_only_message(self):
        issue = {"file": "a.py", "line": 10, "severity": "info", "message": "   "}
        assert validate_issue(issue) is False

    def test_not_a_dict(self):
        assert validate_issue("not a dict") is False
        assert validate_issue(None) is False
        assert validate_issue(42) is False


# ---------------------------------------------------------------------------
# validate_issues
# ---------------------------------------------------------------------------


class TestValidateIssues:
    def test_filters_invalid(self):
        raw = [
            {"file": "a.py", "line": 1, "severity": "error", "message": "ok"},
            {"file": "b.py", "line": "bad", "severity": "warn", "message": "bad line"},
            "not a dict",
        ]
        result = validate_issues(raw)
        assert len(result) == 1
        assert result[0]["file"] == "a.py"

    def test_not_a_list(self):
        assert validate_issues("not a list") == []
        assert validate_issues(None) == []

    def test_all_valid(self):
        raw = [
            {"file": "a.py", "line": 1, "severity": "info", "message": "msg1"},
            {"file": "b.py", "line": 2, "severity": "warn", "message": "msg2"},
        ]
        assert len(validate_issues(raw)) == 2


# ---------------------------------------------------------------------------
# LLMClient provider routing
# ---------------------------------------------------------------------------


class TestLLMClientProvider:
    def test_default_provider_is_gemini(self, monkeypatch):
        monkeypatch.delenv("AI_REVIEW_PROVIDER", raising=False)
        client = LLMClient()
        assert client.provider == "gemini"

    def test_env_provider_override(self, monkeypatch):
        monkeypatch.setenv("AI_REVIEW_PROVIDER", "openai")
        client = LLMClient()
        assert client.provider == "openai"

    def test_explicit_provider_param(self, monkeypatch):
        monkeypatch.delenv("AI_REVIEW_PROVIDER", raising=False)
        client = LLMClient(provider="anthropic")
        assert client.provider == "anthropic"

    def test_invalid_provider_raises(self, monkeypatch):
        monkeypatch.delenv("AI_REVIEW_PROVIDER", raising=False)
        with pytest.raises(ValueError, match="Unsupported"):
            LLMClient(provider="invalid_provider")

    def test_supported_providers(self):
        assert "gemini" in SUPPORTED_PROVIDERS
        assert "openai" in SUPPORTED_PROVIDERS
        assert "anthropic" in SUPPORTED_PROVIDERS
        assert "ollama" in SUPPORTED_PROVIDERS

    def test_model_name_defaults(self, monkeypatch):
        monkeypatch.delenv("AI_REVIEW_PROVIDER", raising=False)
        monkeypatch.delenv("GEMINI_MODEL_NAME", raising=False)
        client = LLMClient(provider="gemini")
        assert client._model_name == "gemini-2.5-flash"

    def test_model_name_env_override(self, monkeypatch):
        monkeypatch.setenv("GEMINI_MODEL_NAME", "gemini-1.5-pro")
        client = LLMClient(provider="gemini")
        assert client._model_name == "gemini-1.5-pro"
