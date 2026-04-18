"""
AI-powered analysis using the Claude API with prompt caching.
Generates fix suggestions and summaries for audit issues.
"""
from __future__ import annotations

import json
from typing import Optional

import anthropic

from config import settings
from auditors.base import Issue

SYSTEM_PROMPT = """You are an expert web developer and SEO specialist reviewing website audit results.
Your job is to provide concise, actionable fix suggestions for detected issues.
Focus on practical, step-by-step fixes. Be specific about file names, code snippets, or config changes where relevant.
Always respond in valid JSON format as specified."""

# Mark the system prompt for caching (it never changes)
CACHED_SYSTEM = [
    {
        "type": "text",
        "text": SYSTEM_PROMPT,
        "cache_control": {"type": "ephemeral"},
    }
]


class AIAnalyzer:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY) if settings.ANTHROPIC_API_KEY else None

    def is_available(self) -> bool:
        return self.client is not None

    def enrich_issues(self, issues: list[Issue], site_url: str) -> list[Issue]:
        """Add AI-generated suggestions to a batch of issues."""
        if not self.client or not issues:
            return issues

        # Group by category for batched requests (stay within token limits)
        from itertools import islice
        BATCH_SIZE = 20

        for batch_start in range(0, len(issues), BATCH_SIZE):
            batch = issues[batch_start: batch_start + BATCH_SIZE]
            self._enrich_batch(batch, site_url)

        return issues

    def _enrich_batch(self, issues: list[Issue], site_url: str) -> None:
        """Call Claude API for a batch of issues and attach suggestions."""
        issues_payload = [
            {
                "index": i,
                "category": iss.category,
                "severity": iss.severity,
                "title": iss.title,
                "description": iss.description,
                "element": iss.element,
                "current_fix": iss.fix_suggestion,
            }
            for i, iss in enumerate(issues)
        ]

        prompt = f"""Website being audited: {site_url}

Here are {len(issues)} audit issues found. For each issue, provide:
1. An improved, specific fix suggestion (2–3 sentences max)
2. A priority score 1–10 (10 = fix immediately)

Respond ONLY with a JSON array, one object per issue:
[
  {{
    "index": 0,
    "ai_suggestion": "Specific actionable fix here...",
    "priority": 8
  }},
  ...
]

Issues:
{json.dumps(issues_payload, indent=2)}"""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=2048,
                system=CACHED_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.content[0].text.strip()
            # Extract JSON array even if there's surrounding text
            start = raw.find("[")
            end = raw.rfind("]") + 1
            if start >= 0 and end > start:
                suggestions = json.loads(raw[start:end])
                for item in suggestions:
                    idx = item.get("index", -1)
                    if 0 <= idx < len(issues):
                        issues[idx].ai_suggestion = item.get("ai_suggestion")
        except Exception:
            pass  # AI enrichment is best-effort; don't break the scan

    def generate_summary(self, site_url: str, issues: list[Issue], pages_crawled: int) -> dict:
        """Generate an AI executive summary of the audit."""
        if not self.client:
            return self._fallback_summary(issues, pages_crawled)

        by_severity = {"critical": 0, "warning": 0, "info": 0}
        by_category: dict[str, int] = {}
        for iss in issues:
            by_severity[iss.severity] = by_severity.get(iss.severity, 0) + 1
            by_category[iss.category] = by_category.get(iss.category, 0) + 1

        top_issues = [
            {"title": iss.title, "category": iss.category, "severity": iss.severity}
            for iss in issues
            if iss.severity == "critical"
        ][:10]

        prompt = f"""Website audit completed for: {site_url}
Pages crawled: {pages_crawled}
Total issues: {len(issues)}
By severity: {json.dumps(by_severity)}
By category: {json.dumps(by_category)}
Top critical issues: {json.dumps(top_issues)}

Generate an executive summary JSON with this structure:
{{
  "overall_score": <0-100, higher is better>,
  "headline": "<one sentence overall verdict>",
  "top_priorities": ["<priority 1>", "<priority 2>", "<priority 3>"],
  "strengths": ["<strength 1>", "<strength 2>"],
  "estimated_fix_time": "<e.g. 2–4 hours>",
  "executive_summary": "<2–3 paragraph plain-language summary>"
}}

Respond ONLY with the JSON object."""

        try:
            response = self.client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=1024,
                system=CACHED_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.content[0].text.strip()
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start >= 0 and end > start:
                summary = json.loads(raw[start:end])
                summary.update(by_severity)
                summary["total_issues"] = len(issues)
                summary["by_category"] = by_category
                summary["pages_crawled"] = pages_crawled
                return summary
        except Exception:
            pass

        return self._fallback_summary(issues, pages_crawled)

    def _fallback_summary(self, issues: list[Issue], pages_crawled: int) -> dict:
        by_severity: dict[str, int] = {"critical": 0, "warning": 0, "info": 0}
        by_category: dict[str, int] = {}
        for iss in issues:
            by_severity[iss.severity] = by_severity.get(iss.severity, 0) + 1
            by_category[iss.category] = by_category.get(iss.category, 0) + 1

        critical = by_severity["critical"]
        total = len(issues)
        score = max(0, 100 - critical * 10 - by_severity["warning"] * 3 - by_severity["info"])
        score = min(100, score)

        return {
            "overall_score": score,
            "headline": f"Found {total} issues ({critical} critical) across {pages_crawled} pages.",
            "top_priorities": [],
            "strengths": [],
            "estimated_fix_time": "Unknown",
            "executive_summary": f"Audit complete. {total} issues found.",
            "total_issues": total,
            "pages_crawled": pages_crawled,
            "by_category": by_category,
            **by_severity,
        }
