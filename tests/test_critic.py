"""Tests for agents/critic.py — dedup, severity filter, budget, nit consolidation."""

import pytest
from typing import Any

from agents.critic import CriticAgent, severity_key, SEVERITY_RANK


# ---------------------------------------------------------------------------
# severity_key
# ---------------------------------------------------------------------------


class TestSeverityKey:
    def test_error_is_highest(self):
        assert severity_key({"severity": "error"}) < severity_key({"severity": "warn"})
        assert severity_key({"severity": "warn"}) < severity_key({"severity": "info"})

    def test_unknown_severity(self):
        assert severity_key({"severity": "unknown"}) == 99

    def test_missing_severity(self):
        assert severity_key({}) == SEVERITY_RANK["info"]


# ---------------------------------------------------------------------------
# CriticAgent.critique
# ---------------------------------------------------------------------------


class TestCriticCritique:
    def test_filters_by_severity(self, sample_issues):
        """With min_severity=warn, info issues should be removed."""
        critic = CriticAgent({"min_severity": "warn", "max_inline_comments": 50})
        result = critic.critique(sample_issues)
        severities = {i["severity"] for i in result}
        assert "info" not in severities
        assert "error" in severities
        assert "warn" in severities

    def test_deduplicates(self, sample_issues):
        """Duplicate issues should be removed."""
        duplicated = sample_issues + [sample_issues[0].copy()]
        critic = CriticAgent({"max_inline_comments": 50})
        result = critic.critique(duplicated)
        # Should not have more issues than unique ones
        assert len(result) <= len(sample_issues)

    def test_sorts_by_severity(self, sample_issues):
        """Issues should be sorted: error first, then warn, then info."""
        critic = CriticAgent({"max_inline_comments": 50})
        result = critic.critique(sample_issues)
        severities = [i["severity"] for i in result]
        # All errors before warns, all warns before infos
        error_idx = [i for i, s in enumerate(severities) if s == "error"]
        warn_idx = [i for i, s in enumerate(severities) if s == "warn"]
        info_idx = [i for i, s in enumerate(severities) if s == "info"]
        if error_idx and warn_idx:
            assert max(error_idx) < min(warn_idx)
        if warn_idx and info_idx:
            assert max(warn_idx) < min(info_idx)

    def test_budget_trimming(self, sample_issues):
        """Should trim to max_comments."""
        critic = CriticAgent({"max_inline_comments": 2})
        result = critic.critique(sample_issues)
        # May consolidate nits, so check it's bounded
        assert len(result) <= 3  # 2 + possible nit consolidation

    def test_empty_input(self):
        critic = CriticAgent()
        result = critic.critique([])
        assert result == []


# ---------------------------------------------------------------------------
# Nit consolidation
# ---------------------------------------------------------------------------


class TestNitConsolidation:
    def test_consolidates_many_infos(self):
        """3+ info issues in the same file should be merged into one."""
        issues = [
            {"file": "a.py", "line": i, "severity": "info", "message": f"nit {i}"}
            for i in range(5)
        ]
        critic = CriticAgent({
            "nit_consolidation": True,
            "nit_threshold": 3,
            "max_inline_comments": 50,
        })
        result = critic.critique(issues)
        # Should consolidate 5 infos into 1 consolidated comment
        consolidated = [i for i in result if i.get("_consolidated")]
        assert len(consolidated) == 1
        assert "5 minor suggestions" in consolidated[0]["message"]

    def test_no_consolidation_below_threshold(self):
        """2 info issues should NOT be consolidated when threshold is 3."""
        issues = [
            {"file": "a.py", "line": i, "severity": "info", "message": f"nit {i}"}
            for i in range(2)
        ]
        critic = CriticAgent({
            "nit_consolidation": True,
            "nit_threshold": 3,
            "max_inline_comments": 50,
        })
        result = critic.critique(issues)
        consolidated = [i for i in result if i.get("_consolidated")]
        assert len(consolidated) == 0

    def test_disabled_consolidation(self):
        """When nit_consolidation is False, infos should not be merged."""
        issues = [
            {"file": "a.py", "line": i, "severity": "info", "message": f"nit {i}"}
            for i in range(5)
        ]
        critic = CriticAgent({
            "nit_consolidation": False,
            "max_inline_comments": 50,
        })
        result = critic.critique(issues)
        assert len(result) == 5


# ---------------------------------------------------------------------------
# Contradiction detection
# ---------------------------------------------------------------------------


class TestContradictionDetection:
    def test_detects_contradictions(self):
        issues = [
            {"file": "a.py", "line": 10, "severity": "warn",
             "message": "msg1", "suggestion": "Use approach A"},
            {"file": "a.py", "line": 10, "severity": "info",
             "message": "msg2", "suggestion": "Use approach B"},
        ]
        contradictions = CriticAgent.detect_contradictions(issues)
        assert len(contradictions) == 1

    def test_no_contradiction_same_suggestion(self):
        issues = [
            {"file": "a.py", "line": 10, "severity": "warn",
             "message": "msg1", "suggestion": "Use approach A"},
            {"file": "a.py", "line": 10, "severity": "info",
             "message": "msg2", "suggestion": "Use approach A"},
        ]
        contradictions = CriticAgent.detect_contradictions(issues)
        assert len(contradictions) == 0

    def test_no_contradiction_different_locations(self):
        issues = [
            {"file": "a.py", "line": 10, "severity": "warn",
             "message": "msg1", "suggestion": "Use A"},
            {"file": "a.py", "line": 20, "severity": "info",
             "message": "msg2", "suggestion": "Use B"},
        ]
        contradictions = CriticAgent.detect_contradictions(issues)
        assert len(contradictions) == 0
