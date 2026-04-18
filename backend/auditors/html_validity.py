"""
HTML/CSS Validity auditor: deprecated elements, duplicate IDs,
missing DOCTYPE, inline style overuse, broken CSS references.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData

DEPRECATED_TAGS = {
    "font": "Use CSS (font-family, font-size, color) instead.",
    "center": "Use CSS (text-align: center; or margin: 0 auto;) instead.",
    "marquee": "Use CSS animations instead.",
    "blink": "Use CSS animations instead.",
    "frame": "Use <iframe> or CSS-based layouts instead.",
    "frameset": "Use modern CSS layout techniques instead.",
    "noframes": "Remove — frames are no longer supported.",
    "applet": "Use <object> or modern alternatives instead.",
    "acronym": "Use <abbr> instead.",
    "big": "Use CSS (font-size) instead.",
    "strike": "Use <del> or <s> with CSS instead.",
    "tt": "Use <code> or CSS instead.",
    "basefont": "Use CSS instead.",
    "dir": "Use <ul> with CSS instead.",
    "isindex": "Use <form> and <input> instead.",
    "menu": "Use <ul> instead (or the <menu> element correctly as a toolbar).",
}


class HTMLValidityAuditor(BaseAuditor):
    name = "html_validity"
    label = "HTML/CSS Validity"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []

        for page in pages:
            if not page.soup or page.status_code != 200:
                continue
            soup = page.soup
            url = page.url
            raw_html = page.html

            # ── DOCTYPE ───────────────────────────────────────────────────────
            if not raw_html.strip().lower().startswith("<!doctype"):
                issues.append(self._issue(
                    "warning", "Missing DOCTYPE declaration",
                    "Without <!DOCTYPE html>, browsers enter quirks mode which causes inconsistent rendering.",
                    url,
                    fix_suggestion="Add <!DOCTYPE html> as the very first line of the HTML document.",
                ))

            # ── Deprecated HTML elements ──────────────────────────────────────
            found_deprecated = {}
            for tag, fix in DEPRECATED_TAGS.items():
                elements = soup.find_all(tag)
                if elements:
                    found_deprecated[tag] = (len(elements), fix)

            for tag, (count, fix) in found_deprecated.items():
                issues.append(self._issue(
                    "warning",
                    f"Deprecated HTML element <{tag}> ({count} occurrence{'s' if count > 1 else ''})",
                    f"The <{tag}> element is deprecated in HTML5 and not supported in modern browsers.",
                    url, element=f"<{tag}>",
                    fix_suggestion=fix,
                ))

            # ── Duplicate IDs ─────────────────────────────────────────────────
            from collections import Counter
            ids = [el["id"] for el in soup.find_all(id=True)]
            id_counts = Counter(ids)
            for id_val, count in id_counts.items():
                if count > 1:
                    issues.append(self._issue(
                        "critical",
                        f"Duplicate ID: #{id_val} ({count}x)",
                        f"The id '{id_val}' appears {count} times. IDs must be unique per page.",
                        url, element=f'id="{id_val}"',
                        fix_suggestion="Make each ID unique. Use class attributes for styling multiple elements.",
                    ))

            # ── Inline styles (excessive use) ─────────────────────────────────
            inline_style_elements = soup.find_all(style=True)
            if len(inline_style_elements) > 20:
                issues.append(self._issue(
                    "warning",
                    f"Excessive inline styles ({len(inline_style_elements)} elements)",
                    "Heavy use of inline styles reduces maintainability and overrides external CSS.",
                    url,
                    fix_suggestion="Move repeated inline styles to a stylesheet. Use classes for styling.",
                ))

            # ── Empty anchor tags ─────────────────────────────────────────────
            empty_anchors = [a for a in soup.find_all("a") if not a.get("href") and not a.get("name")]
            if empty_anchors:
                issues.append(self._issue(
                    "info",
                    f"Anchor tags without href ({len(empty_anchors)})",
                    "Anchor elements without href are not keyboard accessible.",
                    url, element="<a>",
                    fix_suggestion="Add an href attribute or use a <button> element for click actions.",
                ))

            # ── <meta charset> ────────────────────────────────────────────────
            charset_meta = soup.find("meta", charset=True) or soup.find("meta", attrs={"http-equiv": "Content-Type"})
            if not charset_meta:
                issues.append(self._issue(
                    "warning", "Missing charset declaration",
                    "Without a charset declaration, browsers may misinterpret the character encoding.",
                    url, element="<head>",
                    fix_suggestion='Add <meta charset="UTF-8"> as the first element inside <head>.',
                ))

            # ── <head> structure ──────────────────────────────────────────────
            head = soup.find("head")
            if not head:
                issues.append(self._issue(
                    "critical", "Missing <head> element",
                    "Page has no <head> element. This is required for meta tags, CSS, etc.",
                    url, fix_suggestion="Add a <head> section with at minimum <meta charset> and <title>.",
                ))

            # ── Unclosed / malformed tags (heuristic) ─────────────────────────
            open_count = len(re.findall(r"<(?!/)(?!br|hr|img|input|meta|link|area|base|col|embed|param|source|track|wbr)[a-zA-Z]+[^>]*(?<!/)>", raw_html))
            close_count = len(re.findall(r"</[a-zA-Z]+>", raw_html))
            imbalance = open_count - close_count
            if imbalance > 10:
                issues.append(self._issue(
                    "warning",
                    f"Possible unclosed tags (estimated {imbalance} unmatched)",
                    "The HTML appears to have more opening than closing tags, suggesting unclosed elements.",
                    url,
                    fix_suggestion="Validate the HTML with the W3C validator at https://validator.w3.org/",
                ))

            # ── CSS link references ───────────────────────────────────────────
            for link_tag in soup.find_all("link", rel="stylesheet"):
                href = link_tag.get("href", "")
                if href and not href.startswith(("http://", "https://", "//", "data:")):
                    # relative path – check if it looks malformed
                    if " " in href:
                        issues.append(self._issue(
                            "warning",
                            f"Stylesheet path contains spaces: {href}",
                            "Spaces in stylesheet paths may cause loading failures.",
                            url, element=str(link_tag)[:120],
                            fix_suggestion="URL-encode spaces (%20) or remove them from stylesheet paths.",
                        ))

            # ── <script> type="text/javascript" (redundant) ───────────────────
            redundant_type = soup.find_all("script", type=re.compile(r"text/javascript", re.I))
            if len(redundant_type) > 3:
                issues.append(self._issue(
                    "info",
                    f"Redundant type='text/javascript' on {len(redundant_type)} scripts",
                    "type='text/javascript' is the default and does not need to be specified in HTML5.",
                    url,
                    fix_suggestion="Remove the type attribute from <script> tags.",
                ))

        return issues
