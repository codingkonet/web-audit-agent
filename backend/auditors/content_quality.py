"""
Content Quality auditor: placeholder text, thin content,
spelling errors, lorem ipsum, empty sections.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData

PLACEHOLDER_PATTERNS = [
    (r"\blorem\s+ipsum\b", "Lorem Ipsum placeholder text"),
    (r"\bcoming\s+soon\b", "'Coming Soon' placeholder text"),
    (r"\bunder\s+construction\b", "'Under Construction' placeholder text"),
    (r"\bhello[,\s]+world\b", "'Hello World' placeholder text"),
    (r"\bplaceholder\s+text\b", "Generic placeholder text"),
    (r"\btest\s+content\b", "Test content"),
    (r"\bfoo\s+bar\b", "Debug placeholder text"),
    (r"\bdummy\s+text\b", "Dummy text placeholder"),
    (r"\bsample\s+text\b", "Sample text placeholder"),
]

THIN_CONTENT_THRESHOLD = 100  # words
DUPLICATE_CONTENT_THRESHOLD = 0.85


def _count_words(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text))


def _get_visible_text(soup) -> str:
    for tag in soup(["script", "style", "head", "meta", "noscript"]):
        tag.decompose()
    return soup.get_text(separator=" ", strip=True)


class ContentQualityAuditor(BaseAuditor):
    name = "content_quality"
    label = "Content Quality"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []
        page_texts: dict[str, str] = {}

        try:
            from spellchecker import SpellChecker
            spell = SpellChecker()
            spell_available = True
        except ImportError:
            spell_available = False

        for page in pages:
            if not page.soup or page.status_code != 200:
                continue
            soup = page.soup
            url = page.url

            visible_text = _get_visible_text(soup.__copy__() if hasattr(soup, "__copy__") else soup)
            word_count = _count_words(visible_text)
            page_texts[url] = visible_text

            # ── Thin content ──────────────────────────────────────────────────
            if word_count < THIN_CONTENT_THRESHOLD:
                issues.append(self._issue(
                    "warning",
                    f"Thin content: {word_count} words",
                    f"Page has only {word_count} words of visible content. Search engines may consider this low-value.",
                    url,
                    fix_suggestion="Expand the page with meaningful, relevant content (aim for 300+ words for key pages).",
                ))

            # ── Placeholder text ──────────────────────────────────────────────
            text_lower = visible_text.lower()
            for pattern, label in PLACEHOLDER_PATTERNS:
                if re.search(pattern, text_lower, re.IGNORECASE):
                    # Find context
                    match = re.search(pattern, visible_text, re.IGNORECASE)
                    context = visible_text[max(0, match.start()-30):match.end()+30] if match else ""
                    issues.append(self._issue(
                        "critical",
                        f"Placeholder text found: {label}",
                        f"Production page contains {label}. Context: '...{context}...'",
                        url,
                        fix_suggestion=f"Replace {label} with real production content.",
                    ))

            # ── Empty sections / divs ─────────────────────────────────────────
            empty_sections = []
            for tag in soup.find_all(["section", "article", "aside", "div"]):
                text = tag.get_text(strip=True)
                children_with_content = [
                    c for c in tag.children
                    if hasattr(c, "get_text") and c.get_text(strip=True)
                ]
                if not text and not tag.find(["img", "video", "iframe", "svg"]):
                    empty_sections.append(tag.name)

            if len(empty_sections) > 3:
                issues.append(self._issue(
                    "info",
                    f"Empty content sections ({len(empty_sections)})",
                    f"{len(empty_sections)} empty <section>/<article>/<div> elements found. "
                    "These may indicate incomplete content or layout artefacts.",
                    url,
                    fix_suggestion="Remove empty container elements or populate them with content.",
                ))

            # ── Broken/missing image alt context ─────────────────────────────
            images_no_src = [img for img in soup.find_all("img") if not img.get("src")]
            if images_no_src:
                issues.append(self._issue(
                    "warning",
                    f"Images without src ({len(images_no_src)})",
                    f"{len(images_no_src)} <img> element(s) have no src attribute.",
                    url,
                    fix_suggestion="Add src attributes to all <img> elements or remove unused img tags.",
                ))

            # ── Copyright year check ──────────────────────────────────────────
            import datetime
            current_year = datetime.datetime.utcnow().year
            copyright_match = re.search(r"©\s*(\d{4})", visible_text)
            if copyright_match:
                copyright_year = int(copyright_match.group(1))
                if copyright_year < current_year - 1:
                    issues.append(self._issue(
                        "info",
                        f"Outdated copyright year: {copyright_year}",
                        f"The copyright notice shows {copyright_year}, which may signal an unmaintained site.",
                        url,
                        fix_suggestion=f"Update the copyright year to {current_year} or use a dynamic range (e.g., 2020–{current_year}).",
                    ))

            # ── Spelling check ────────────────────────────────────────────────
            if spell_available and word_count > 20:
                words = re.findall(r"\b[a-zA-Z]{4,}\b", visible_text)
                misspelled = spell.unknown(words[:500])  # limit for performance
                # Filter common technical terms / proper nouns
                filtered = [w for w in misspelled if w.isalpha() and not w[0].isupper()]
                if len(filtered) > 5:
                    sample = list(filtered)[:10]
                    issues.append(self._issue(
                        "info",
                        f"Possible spelling errors ({len(filtered)} words)",
                        f"Potential misspellings detected: {', '.join(sample)}{'...' if len(filtered) > 10 else ''}",
                        url,
                        fix_suggestion="Review and correct the identified spelling errors.",
                    ))

        # ── Near-duplicate pages ──────────────────────────────────────────────
        urls = list(page_texts.keys())
        for i in range(len(urls)):
            for j in range(i + 1, len(urls)):
                text_a = page_texts[urls[i]]
                text_b = page_texts[urls[j]]
                if len(text_a) < 100 or len(text_b) < 100:
                    continue
                # Simple overlap ratio
                words_a = set(re.findall(r"\b\w{4,}\b", text_a.lower()))
                words_b = set(re.findall(r"\b\w{4,}\b", text_b.lower()))
                if not words_a or not words_b:
                    continue
                overlap = len(words_a & words_b) / max(len(words_a), len(words_b))
                if overlap > DUPLICATE_CONTENT_THRESHOLD:
                    issues.append(self._issue(
                        "warning",
                        "Near-duplicate page content detected",
                        f"Pages {urls[i]} and {urls[j]} share ~{overlap*100:.0f}% of their content. "
                        "Duplicate content can hurt SEO rankings.",
                        urls[i],
                        fix_suggestion="Consolidate near-duplicate pages or use canonical tags to indicate the preferred version.",
                    ))

        return issues
