"""AgentOrchestrator — LangGraph-powered pipeline that drives the full review.

The graph topology is defined in ``agents.graph`` and compiled into a
runnable that replaces the previous hand-rolled state-machine loop.

Pipeline:
  fetch_pr → plan_and_diff →[skip?]→ run_linters → review_chunks
                                 │                       │
                                 ▼              [budget expired?]
                          post_comments ◄── critique ◄───┘
                                 │
                                 ▼
                            summarize → END

On unrecoverable node failure → fail_gracefully → END
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from tools.common import (
    TimeBudget,
    get_logger,
    load_json_file,
    write_audit_log,
    env_int,
    env_or,
)
from tools.github_client import GitHubClient, PRMetadata
from tools.llm_client import LLMClient
from tools.linters import LintResult

from agents.planner import PlannerAgent, ReviewPlan
from agents.reviewer import ReviewerAgent
from agents.critic import CriticAgent
from agents.commenter import CommentAgent
from agents.graph import build_review_graph, ReviewState

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Review Persona Presets
# ---------------------------------------------------------------------------

PERSONA_PRESETS: dict[str, dict[str, Any]] = {
    "strict": {
        "critic": {"min_severity": "info"},
        "commenter": {
            "review_event": "REQUEST_CHANGES",
            "blocking_severities": ["error", "warn"],
            "max_inline_comments": 40,
            "enable_approval": True,
        },
        "orchestrator": {"max_comments": 40},
    },
    "balanced": {
        "critic": {"min_severity": "info"},
        "commenter": {
            "review_event": "COMMENT",
            "blocking_severities": ["error", "warn"],
            "max_inline_comments": 25,
            "enable_approval": True,
        },
        "orchestrator": {"max_comments": 25},
    },
    "lenient": {
        "critic": {"min_severity": "warn"},
        "commenter": {
            "review_event": "COMMENT",
            "blocking_severities": ["error"],
            "max_inline_comments": 15,
            "enable_approval": False,
        },
        "orchestrator": {"max_comments": 15},
    },
    "security-only": {
        "critic": {"min_severity": "error"},
        "commenter": {
            "review_event": "REQUEST_CHANGES",
            "blocking_severities": ["error"],
            "max_inline_comments": 10,
            "enable_approval": True,
        },
        "orchestrator": {"max_comments": 10},
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge *override* into *base* (override wins)."""
    result = dict(base)
    for key, val in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(val, dict):
            result[key] = _deep_merge(result[key], val)
        else:
            result[key] = val
    return result


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class AgentOrchestrator:
    """Drives the end-to-end agentic review loop via a compiled LangGraph."""

    def __init__(
        self,
        repo: str,
        pr_number: int,
        workspace: str = ".",
        config_path: str = ".ai-reviewer.json",
        policy_path: str = "configs/agent_policy.json",
        templates_path: str = "policies/prompt_templates.json",
        dry_run: bool = False,
        audit_log: str | None = None,
    ):
        self.repo = repo
        self.pr_number = pr_number
        self.workspace = workspace
        self.dry_run = dry_run
        self.audit_log = audit_log

        # Load configuration layers
        resolved_config = Path(workspace) / config_path if not Path(config_path).is_absolute() else Path(config_path)
        self.config = load_json_file(resolved_config)
        self.policy = load_json_file(policy_path)
        self.templates = load_json_file(templates_path)

        # Apply persona presets if configured
        persona_name = self.config.get("persona", "").lower().strip()
        if persona_name and persona_name in PERSONA_PRESETS:
            logger.info("Applying review persona: %s", persona_name)
            persona = PERSONA_PRESETS[persona_name]
            self.policy = _deep_merge(self.policy, persona)

        # Merge configs (config overrides policy)
        linters_config = self.config.get("linters") or self.policy.get("linters")
        language_map = self.config.get("language_map") or self.templates.get("language_map")
        ansible_path_markers = self.config.get("ansible_path_markers") or self.templates.get("ansible_path_markers")
        secret_patterns = self.config.get("secret_patterns") or self.policy.get("secret_patterns")
        unsafe_patterns = self.config.get("unsafe_patterns") or self.policy.get("unsafe_patterns")

        # Review scope controls
        focus_areas = self.config.get("focus_areas", [])
        ignore_paths = self.config.get("ignore_paths", [])

        # Budget
        orch_policy = self.policy.get("orchestrator", {})
        max_seconds = env_int("AI_REVIEW_TIMEOUT", orch_policy.get("max_runtime_seconds", 300))
        self.budget = TimeBudget(max_seconds)
        self.max_retries: int = orch_policy.get("max_retries_per_state", 2)
        self.max_comments: int = env_int(
            "AI_REVIEW_MAX_COMMENTS",
            orch_policy.get("max_comments", 20),
        )

        # Instantiate tools
        self.gh = GitHubClient()
        self.llm = LLMClient(
            max_retries=self.policy.get("reviewer", {}).get("schema_failure_retries", 2),
        )

        # Instantiate agents
        self.planner = PlannerAgent(
            policy=self.policy.get("planner", {}),
            language_map=language_map,
            ansible_path_markers=ansible_path_markers,
            linters_config=linters_config,
            focus_areas=focus_areas,
            ignore_paths=ignore_paths,
        )
        self.reviewer = ReviewerAgent(
            llm=self.llm,
            prompt_templates=self.templates,
            policy=self.policy.get("reviewer", {}),
            secret_patterns=secret_patterns,
            unsafe_patterns=unsafe_patterns,
        )

        # Merge commenter policy with project-level config overrides
        commenter_policy = dict(self.policy.get("commenter", {}))
        commenter_config = self.config.get("commenter", {})
        commenter_policy.update(commenter_config)

        self.critic = CriticAgent({
            **self.policy.get("critic", {}),
            "max_inline_comments": self.max_comments,
            "nit_consolidation": commenter_policy.get("nit_consolidation", True),
            "nit_threshold": commenter_policy.get("nit_threshold", 3),
        })
        self.commenter = CommentAgent(
            gh=self.gh,
            policy=commenter_policy,
            dry_run=self.dry_run,
        )

        # Build compiled LangGraph
        self._graph = build_review_graph(
            gh=self.gh,
            llm=self.llm,
            planner=self.planner,
            reviewer=self.reviewer,
            critic=self.critic,
            commenter=self.commenter,
            budget=self.budget,
            max_retries=self.max_retries,
            max_comments=self.max_comments,
        )

    # -- main entry point ----------------------------------------------------

    def run(self) -> dict[str, Any]:
        """Execute the LangGraph review pipeline.  Returns a receipt dict."""
        logger.info(
            "Orchestrator starting (LangGraph): repo=%s pr=%d dry_run=%s workspace=%s",
            self.repo,
            self.pr_number,
            self.dry_run,
            self.workspace,
        )

        # Seed the initial graph state
        initial_state: ReviewState = {
            "repo": self.repo,
            "pr_number": self.pr_number,
            "dry_run": self.dry_run,
            "workspace": self.workspace,
            "raw_diff": "",
            "linter_results": [],
            "raw_issues": [],
            "validated_issues": [],
            "summary": "",
            "receipt": {},
            "skip_review": False,
            "error": "",
            "current_node": "",
        }

        # Invoke the compiled graph
        final_state = self._graph.invoke(initial_state)

        result = self._build_result(final_state)
        if self.audit_log:
            write_audit_log(self.audit_log, result)
        return result

    # -- helpers -------------------------------------------------------------

    def _build_result(self, state: dict[str, Any]) -> dict[str, Any]:
        """Convert final graph state into the legacy receipt dict."""
        plan = state.get("plan")
        final_node = state.get("current_node", "unknown")
        has_error = bool(state.get("error"))

        if has_error:
            final_state_label = "FAIL_GRACEFULLY"
        elif final_node == "summarize":
            final_state_label = "DONE"
        else:
            final_state_label = final_node.upper()

        return {
            "repo": self.repo,
            "pr_number": self.pr_number,
            "final_state": final_state_label,
            "elapsed_seconds": round(self.budget.elapsed, 2),
            "total_raw_issues": len(state.get("raw_issues", [])),
            "total_validated_issues": len(state.get("validated_issues", [])),
            "receipt": state.get("receipt", {}),
            "dry_run": self.dry_run,
            "plan": plan.to_dict() if plan and hasattr(plan, "to_dict") else None,
        }

