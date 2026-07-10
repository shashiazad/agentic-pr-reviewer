"""Shared test fixtures for the AI PR Reviewer test suite."""

from __future__ import annotations

import pytest
from dataclasses import dataclass
from typing import Any

from tools.github_client import PRMetadata
from tools.diff_utils import FileDiff, DiffHunk, DiffChunk
from agents.planner import FileTask, ReviewPlan


# ---------------------------------------------------------------------------
# Sample PR metadata
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_pr() -> PRMetadata:
    """A realistic PR metadata fixture."""
    return PRMetadata(
        repo="testowner/testrepo",
        pr_number=42,
        title="Add user authentication",
        author="developer123",
        base_sha="abc123",
        head_sha="def456",
        additions=150,
        deletions=30,
        changed_files=5,
    )


# ---------------------------------------------------------------------------
# Sample diffs
# ---------------------------------------------------------------------------


SAMPLE_UNIFIED_DIFF = """\
diff --git a/src/auth.py b/src/auth.py
new file mode 100644
--- /dev/null
+++ b/src/auth.py
@@ -0,0 +1,15 @@
+import os
+
+PASSWORD = "super_secret_password_123"
+
+def authenticate(user, password):
+    if password == PASSWORD:
+        return True
+    return False
+
+def get_api_key():
+    api_key = "AKIAIOSFODNN7EXAMPLE"
+    return api_key
+
+def run_command(cmd):
+    eval(cmd)
diff --git a/src/utils.py b/src/utils.py
--- a/src/utils.py
+++ b/src/utils.py
@@ -1,5 +1,8 @@
 import json
+import subprocess
 
 def parse_config(path):
     with open(path) as f:
         return json.load(f)
+
+def run_shell(cmd):
+    subprocess.run(cmd, shell=True)
diff --git a/package-lock.json b/package-lock.json
--- a/package-lock.json
+++ b/package-lock.json
@@ -1,3 +1,3 @@
 {
-  "version": "1.0.0"
+  "version": "1.0.1"
 }
"""


@pytest.fixture
def sample_diff() -> str:
    return SAMPLE_UNIFIED_DIFF


@pytest.fixture
def sample_file_diff() -> FileDiff:
    """A pre-parsed FileDiff for src/auth.py."""
    hunk = DiffHunk(
        header="@@ -0,0 +1,15 @@",
        old_start=0,
        old_count=0,
        new_start=1,
        new_count=15,
        lines=[
            "+import os",
            "+",
            '+PASSWORD = "super_secret_password_123"',
            "+",
            "+def authenticate(user, password):",
            "+    if password == PASSWORD:",
            "+        return True",
            "+    return False",
            "+",
            "+def get_api_key():",
            '+    api_key = "AKIAIOSFODNN7EXAMPLE"',
            "+    return api_key",
            "+",
            "+def run_command(cmd):",
            "+    eval(cmd)",
        ],
    )
    return FileDiff(
        filename="src/auth.py",
        status="added",
        hunks=[hunk],
        is_new=True,
    )


# ---------------------------------------------------------------------------
# Sample review issues
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_issues() -> list[dict[str, Any]]:
    """A set of review issues with varying severities."""
    return [
        {
            "file": "src/auth.py",
            "line": 3,
            "severity": "error",
            "category": "security",
            "message": "Hardcoded password detected",
            "suggestion": "Use environment variables or a secret manager.",
        },
        {
            "file": "src/auth.py",
            "line": 11,
            "severity": "error",
            "category": "security",
            "message": "AWS access key detected",
            "suggestion": "Remove and rotate this key immediately.",
        },
        {
            "file": "src/auth.py",
            "line": 15,
            "severity": "error",
            "category": "security",
            "message": "Use of eval()",
            "suggestion": "Avoid eval() on untrusted input.",
        },
        {
            "file": "src/utils.py",
            "line": 8,
            "severity": "warn",
            "category": "security",
            "message": "subprocess with shell=True",
            "suggestion": "Prefer shell=False with a list of args.",
        },
        {
            "file": "src/auth.py",
            "line": 5,
            "severity": "info",
            "category": "code-quality",
            "message": "Missing type hints on authenticate()",
            "suggestion": "Add type annotations.",
        },
        {
            "file": "src/auth.py",
            "line": 10,
            "severity": "info",
            "category": "code-quality",
            "message": "Missing docstring for get_api_key()",
            "suggestion": None,
        },
        {
            "file": "src/auth.py",
            "line": 14,
            "severity": "info",
            "category": "code-quality",
            "message": "Missing docstring for run_command()",
            "suggestion": None,
        },
    ]


# ---------------------------------------------------------------------------
# Sample review plan
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_plan(sample_pr: PRMetadata, sample_file_diff: FileDiff) -> ReviewPlan:
    """A ReviewPlan with one file task."""
    chunk = DiffChunk(
        file="src/auth.py",
        hunk_header="@@ -0,0 +1,15 @@",
        context="\n".join(sample_file_diff.hunks[0].lines),
        start_line=1,
        end_line=15,
    )
    task = FileTask(
        filename="src/auth.py",
        language="python",
        chunks=[chunk],
    )
    return ReviewPlan(
        pr=sample_pr,
        file_tasks=[task],
        total_chunks=1,
        estimated_llm_calls=2,
        linters_to_run=["black"],
    )


# ---------------------------------------------------------------------------
# Mock LLM client
# ---------------------------------------------------------------------------


class MockLLMClient:
    """A deterministic LLM client for testing that returns canned responses."""

    def __init__(self, responses: list[str] | None = None):
        self.responses = responses or ['[]']
        self._call_count = 0
        self.calls: list[tuple[str, str]] = []

    def review_chunk(self, system_prompt: str, user_prompt: str, **kwargs) -> list[dict]:
        self.calls.append((system_prompt, user_prompt))
        idx = min(self._call_count, len(self.responses) - 1)
        self._call_count += 1
        # Return empty list (simulating no issues found)
        return []

    def summarize_pr(self, system_prompt: str, user_prompt: str, **kwargs) -> str:
        self.calls.append((system_prompt, user_prompt))
        return "## Code Review Summary\n\nNo issues found."


@pytest.fixture
def mock_llm() -> MockLLMClient:
    return MockLLMClient()
