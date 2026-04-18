from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from crawler import PageData


@dataclass
class Issue:
    category: str
    severity: str          # critical / warning / info
    title: str
    description: str
    page_url: str
    element: Optional[str] = None
    fix_suggestion: str = ""
    ai_suggestion: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "page_url": self.page_url,
            "element": self.element,
            "fix_suggestion": self.fix_suggestion,
            "ai_suggestion": self.ai_suggestion,
        }


class BaseAuditor:
    name: str = "base"
    label: str = "Base"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        """Run audit across all crawled pages. Override in subclasses."""
        raise NotImplementedError

    def _issue(
        self,
        severity: str,
        title: str,
        description: str,
        page_url: str,
        element: Optional[str] = None,
        fix_suggestion: str = "",
    ) -> Issue:
        return Issue(
            category=self.name,
            severity=severity,
            title=title,
            description=description,
            page_url=page_url,
            element=element,
            fix_suggestion=fix_suggestion,
        )
