"""Tests for tools/common.py — hashing, redaction, config helpers, budget timer."""

import json
import time
import pytest
from pathlib import Path

from tools.common import (
    stable_hash,
    redact_secrets,
    load_json_file,
    env_int,
    env_float,
    env_or,
    TimeBudget,
)


# ---------------------------------------------------------------------------
# stable_hash
# ---------------------------------------------------------------------------


class TestStableHash:
    def test_deterministic(self):
        h1 = stable_hash("file.py", 10, "some message", 12)
        h2 = stable_hash("file.py", 10, "some message", 12)
        assert h1 == h2

    def test_different_inputs_different_hashes(self):
        h1 = stable_hash("a.py", 1, "msg", 12)
        h2 = stable_hash("b.py", 1, "msg", 12)
        assert h1 != h2

    def test_respects_length(self):
        h8 = stable_hash("f", 1, "m", 8)
        h16 = stable_hash("f", 1, "m", 16)
        assert len(h8) == 8
        assert len(h16) == 16

    def test_hex_characters(self):
        h = stable_hash("f", 1, "m", 12)
        assert all(c in "0123456789abcdef" for c in h)


# ---------------------------------------------------------------------------
# redact_secrets
# ---------------------------------------------------------------------------


class TestRedactSecrets:
    def test_password_redacted(self):
        text = 'password = "my_secret_value"'
        result = redact_secrets(text)
        assert "my_secret_value" not in result
        assert "[REDACTED]" in result

    def test_api_key_redacted(self):
        text = "api_key: some_long_api_key_value"
        result = redact_secrets(text)
        assert "some_long_api_key_value" not in result

    def test_github_pat_redacted(self):
        text = "token=ghp_abcdefghijklmnopqrstuvwxyz"
        result = redact_secrets(text)
        assert "ghp_abcdefghijklmnopqrstuvwxyz" not in result

    def test_aws_key_redacted(self):
        text = "key=AKIAIOSFODNN7EXAMPLE"
        result = redact_secrets(text)
        assert "AKIAIOSFODNN7EXAMPLE" not in result

    def test_private_key_redacted(self):
        text = "-----BEGIN RSA PRIVATE KEY-----"
        result = redact_secrets(text)
        assert "BEGIN RSA PRIVATE KEY" not in result

    def test_safe_text_unchanged(self):
        text = "This is a normal log message with no secrets"
        assert redact_secrets(text) == text


# ---------------------------------------------------------------------------
# load_json_file
# ---------------------------------------------------------------------------


class TestLoadJsonFile:
    def test_loads_valid_json(self, tmp_path):
        f = tmp_path / "config.json"
        f.write_text('{"key": "value"}')
        result = load_json_file(f)
        assert result == {"key": "value"}

    def test_missing_file_returns_empty(self, tmp_path):
        f = tmp_path / "missing.json"
        result = load_json_file(f)
        assert result == {}


# ---------------------------------------------------------------------------
# env helpers
# ---------------------------------------------------------------------------


class TestEnvHelpers:
    def test_env_int_default(self, monkeypatch):
        monkeypatch.delenv("TEST_VAR", raising=False)
        assert env_int("TEST_VAR", 42) == 42

    def test_env_int_override(self, monkeypatch):
        monkeypatch.setenv("TEST_VAR", "100")
        assert env_int("TEST_VAR", 42) == 100

    def test_env_int_invalid(self, monkeypatch):
        monkeypatch.setenv("TEST_VAR", "not_a_number")
        assert env_int("TEST_VAR", 42) == 42

    def test_env_float_default(self, monkeypatch):
        monkeypatch.delenv("TEST_VAR", raising=False)
        assert env_float("TEST_VAR", 0.5) == 0.5

    def test_env_float_override(self, monkeypatch):
        monkeypatch.setenv("TEST_VAR", "0.9")
        assert env_float("TEST_VAR", 0.5) == 0.9


# ---------------------------------------------------------------------------
# TimeBudget
# ---------------------------------------------------------------------------


class TestTimeBudget:
    def test_not_expired_initially(self):
        budget = TimeBudget(300)
        assert not budget.expired
        assert budget.remaining > 0

    def test_elapsed_increases(self):
        budget = TimeBudget(300)
        e1 = budget.elapsed
        time.sleep(0.05)
        e2 = budget.elapsed
        assert e2 > e1

    def test_expires(self):
        budget = TimeBudget(0)
        assert budget.expired
        assert budget.remaining == 0.0

    def test_check_raises(self):
        budget = TimeBudget(0)
        with pytest.raises(RuntimeError, match="exhausted"):
            budget.check("test_step")
