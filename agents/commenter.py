"""CommentAgent — posts idempotent summary and inline comments via GitHub API."""

from __future__ import annotations

import json
from typing import Any

from tools.common import get_logger, redact_secrets
from tools.github_client import GitHubClient

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# PR size label configuration
# ---------------------------------------------------------------------------

DEFAULT_SIZE_BUCKETS: list[tuple[int, str, str]] = [
    # (max_changes, label_name, color)
    (10, "size/XS", "3CBF00"),
    (50, "size/S", "5D9801"),
    (200, "size/M", "7F7203"),
    (500, "size/L", "A14C05"),
    (999_999, "size/XL", "C32607"),
]

# ---------------------------------------------------------------------------
# CommentAgent
# ---------------------------------------------------------------------------

DEFAULT_SUMMARY_MARKER = "<!-- AI-REVIEW-SUMMARY -->"
BOT_NAME = "Code Reviewer"


class CommentAgent:
    """Posts review comments to GitHub.  Supports dry-run mode."""

    def __init__(
        self,
        gh: GitHubClient,
        policy: dict[str, Any] | None = None,
        dry_run: bool = False,
    ):
        self.gh = gh
        self.policy = policy or {}
        self.dry_run = dry_run
        self.summary_marker: str = self.policy.get(
            "summary_marker", DEFAULT_SUMMARY_MARKER
        )
        self.max_inline: int = self.policy.get("max_inline_comments", 20)

    # -- public API ----------------------------------------------------------

    def post_results(
        self,
        repo: str,
        pr_number: int,
        head_sha: str,
        issues: list[dict[str, Any]],
        summary_text: str,
    ) -> dict[str, Any]:
        """Post summary + inline comments.  Returns receipt dict."""
        receipt: dict[str, Any] = {
            "summary_id": None,
            "inline_ids": [],
            "dry_run": self.dry_run,
            "total_issues": len(issues),
        }

        # --- Summary comment (idempotent) ---
        summary_body = (
            f"{self.summary_marker}\n\n{summary_text}"
        )
        receipt["summary_id"] = self._upsert_summary(repo, pr_number, summary_body)

        # --- Inline comments ---
        inline_issues = issues[: self.max_inline]
        if self.dry_run:
            receipt["inline_ids"] = [
                {"file": i.get("file"), "line": i.get("line"), "dry_run": True}
                for i in inline_issues
            ]
            logger.info("Dry-run: would post %d inline comments", len(inline_issues))
            return receipt

        # Determine review event dynamically
        event_policy = self.policy.get("review_event", "COMMENT")
        enable_approval = self.policy.get("enable_approval", False)
        blocking_severities = self.policy.get("blocking_severities", ["error"])

        has_blocking = any(i.get("severity") in blocking_severities for i in issues)

        if has_blocking:
            review_event = "REQUEST_CHANGES" if event_policy == "REQUEST_CHANGES" else "COMMENT"
        elif enable_approval and not issues:
            review_event = "APPROVE"
        else:
            review_event = "COMMENT"

        # Prefer batch review API for efficiency
        review_comments = self._build_review_comments(inline_issues)

        # Call post_review if we have inline comments OR if it's an approval review
        if review_comments or review_event == "APPROVE":
            try:
                if review_event == "APPROVE":
                    body_text = "Review completed. Everything looks good!"
                else:
                    body_text = f"Found **{len(issues)}** issue(s) that need attention. Please review the inline comments below."

                review_id = self.gh.post_review(
                    repo=repo,
                    pr=pr_number,
                    commit_sha=head_sha,
                    body=body_text,
                    comments=review_comments,
                    event=review_event,
                )
                receipt["inline_ids"].append({"review_id": review_id, "event": review_event})
                logger.info(
                    "Submitted batch review (event=%s, comments=%d, review_id=%s)",
                    review_event,
                    len(review_comments),
                    review_id,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Batch review failed (%s); falling back to individual comments",
                    str(exc)[:200],
                )
                self._post_individual_comments(
                    repo, pr_number, head_sha, inline_issues, receipt
                )

        return receipt

    # -- summary helpers -----------------------------------------------------

    def _upsert_summary(self, repo: str, pr_number: int, body: str) -> str | None:
        """Create or update the summary comment."""
        if self.dry_run:
            logger.info("Dry-run: would upsert summary comment")
            return "dry-run"

        existing_id = self.gh.find_bot_comment(repo, pr_number, self.summary_marker)
        if existing_id:
            cid = self.gh.update_issue_comment(repo, existing_id, body)
            logger.info("Updated summary comment %s", cid)
            return cid
        else:
            cid = self.gh.post_issue_comment(repo, pr_number, body)
            logger.info("Created summary comment %s", cid)
            return cid

    # -- inline helpers ------------------------------------------------------

    @staticmethod
    def _build_review_comments(
        issues: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Convert issue dicts to GitHub review comment payloads."""
        comments: list[dict[str, Any]] = []
        for iss in issues:
            path = iss.get("file", "")
            line = iss.get("line")
            if not path or not isinstance(line, int):
                continue

            severity = iss.get("severity", "info").upper()
            category = iss.get("category", "")
            message = iss.get("message", "")
            suggestion = iss.get("suggestion")
            dedupe_hash = iss.get("_hash", "")

            body_parts = [
                f"**{severity}** | `{category}`",
                "",
                message,
            ]
            if suggestion:
                body_parts.extend([
                    "",
                    f"**Suggestion:** {suggestion}",
                ])
            if dedupe_hash:
                body_parts.append(f"<!-- ai-review-hash:{dedupe_hash} -->")

            comments.append({
                "path": path,
                "line": line,
                "side": "RIGHT",
                "body": "\n".join(body_parts),
            })
        return comments

    def _post_individual_comments(
        self,
        repo: str,
        pr_number: int,
        head_sha: str,
        issues: list[dict[str, Any]],
        receipt: dict[str, Any],
    ) -> None:
        """Fallback: post inline comments one by one."""
        for iss in issues:
            path = iss.get("file", "")
            line = iss.get("line")
            if not path or not isinstance(line, int):
                continue
            severity = iss.get("severity", "info").upper()
            category = iss.get("category", "")
            message = iss.get("message", "")
            suggestion = iss.get("suggestion")
            body_parts = [
                f"**{severity}** | `{category}`",
                "",
                message,
            ]
            if suggestion:
                body_parts.extend(["", f"**Suggestion:** {suggestion}"])
            body = "\n".join(body_parts)
            try:
                cid = self.gh.post_inline_comment_basic(
                    repo=repo,
                    pr=pr_number,
                    commit_sha=head_sha,
                    path=path,
                    line=line,
                    body=body,
                )
                receipt["inline_ids"].append(cid)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to post inline comment on %s:%d — %s",
                    path,
                    line,
                    str(exc)[:200],
                )

    # -- dry-run output ------------------------------------------------------

    def dry_run_output(
        self,
        issues: list[dict[str, Any]],
        summary_text: str,
    ) -> str:
        """Return a JSON string of what would be posted (for --dry-run mode)."""
        return json.dumps(
            {
                "summary": summary_text,
                "comments": [
                    {
                        "file": i.get("file"),
                        "line": i.get("line"),
                        "severity": i.get("severity"),
                        "message": i.get("message"),
                        "suggestion": i.get("suggestion"),
                    }
                    for i in issues
                ],
            },
            indent=2,
        )

    # -- PR size labeling ----------------------------------------------------

    def label_pr_size(
        self,
        repo: str,
        pr_number: int,
        additions: int,
        deletions: int,
        buckets: list[tuple[int, str, str]] | None = None,
    ) -> str | None:
        """Apply a size label (e.g., ``size/M``) to the PR based on total changes.

        Returns the label name applied, or None if dry-run or labeling is disabled.
        """
        if self.dry_run:
            total = additions + deletions
            logger.info("Dry-run: would label PR #%d as size based on %d changes", pr_number, total)
            return None

        if not self.policy.get("enable_size_labels", False):
            return None

        buckets = buckets or DEFAULT_SIZE_BUCKETS
        total = additions + deletions
        label_name = buckets[-1][1]  # default to largest
        label_color = buckets[-1][2]

        for max_changes, name, color in buckets:
            if total <= max_changes:
                label_name = name
                label_color = color
                break

        # Remove any existing size/* labels first
        self.gh.remove_labels_by_prefix(repo, pr_number, "size/")

        # Ensure label exists in repo, then apply it
        self.gh.create_label(repo, label_name, label_color, f"PR size: {label_name.split('/')[-1]}")
        self.gh.add_label(repo, pr_number, label_name)

        logger.info("Labeled PR #%d as %s (%d changes)", pr_number, label_name, total)
        return label_name

