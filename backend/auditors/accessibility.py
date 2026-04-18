"""
Accessibility (a11y) auditor: ARIA, form labels, lang attr,
keyboard navigation, landmarks, contrast hints.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData

GENERIC_LINK_TEXTS = {"click here", "here", "read more", "more", "learn more", "link", "this", "info", "details"}


class AccessibilityAuditor(BaseAuditor):
    name = "accessibility"
    label = "Accessibility (a11y)"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []

        for page in pages:
            if not page.soup or page.status_code != 200:
                continue
            soup = page.soup
            url = page.url

            # ── lang attribute on <html> ──────────────────────────────────────
            html_tag = soup.find("html")
            if not html_tag or not html_tag.get("lang"):
                issues.append(self._issue(
                    "critical", "Missing lang attribute on <html>",
                    "Screen readers need the lang attribute to use the correct language pronunciation.",
                    url, element="<html>",
                    fix_suggestion='Add lang attribute: <html lang="en"> (or appropriate language code).',
                ))

            # ── Images: missing alt text ──────────────────────────────────────
            for img in soup.find_all("img"):
                if img.get("role") == "presentation":
                    continue
                src = img.get("src", "")[:80]
                alt = img.get("alt")
                aria_label = img.get("aria-label") or img.get("aria-labelledby")
                if alt is None and not aria_label:
                    issues.append(self._issue(
                        "critical", "Image missing alt text",
                        "Images must have alt text for screen reader users.",
                        url, element=f'<img src="{src}">',
                        fix_suggestion='Add alt="[descriptive text]" or alt="" for decorative images.',
                    ))

            # ── Form inputs: missing labels ───────────────────────────────────
            for inp in soup.find_all(["input", "select", "textarea"]):
                input_type = inp.get("type", "text").lower()
                if input_type in ("hidden", "submit", "button", "reset", "image"):
                    continue
                inp_id = inp.get("id")
                aria_label = inp.get("aria-label") or inp.get("aria-labelledby")
                placeholder_only = inp.get("placeholder") and not aria_label
                has_label = bool(inp_id and soup.find("label", attrs={"for": inp_id}))

                if not has_label and not aria_label:
                    el_str = str(inp)[:120]
                    issues.append(self._issue(
                        "critical", f"Form input missing label",
                        "Form inputs must have an associated <label> or aria-label for accessibility.",
                        url, element=el_str,
                        fix_suggestion="Add a <label for='inputId'> element or aria-label attribute to each input.",
                    ))
                elif placeholder_only:
                    issues.append(self._issue(
                        "warning", "Input uses placeholder as only label",
                        "Placeholder text disappears on input and is insufficient as a label.",
                        url, element=str(inp)[:120],
                        fix_suggestion="Add a persistent <label> element; keep the placeholder as a hint only.",
                    ))

            # ── Buttons: no accessible name ───────────────────────────────────
            for btn in soup.find_all("button"):
                text = btn.get_text(strip=True)
                aria_label = btn.get("aria-label") or btn.get("aria-labelledby")
                has_img_alt = any(img.get("alt") for img in btn.find_all("img"))
                if not text and not aria_label and not has_img_alt:
                    issues.append(self._issue(
                        "critical", "Button has no accessible name",
                        "Buttons must have visible text or an aria-label for screen reader users.",
                        url, element=str(btn)[:120],
                        fix_suggestion="Add descriptive text content or aria-label to the button.",
                    ))

            # ── Links: generic text ───────────────────────────────────────────
            generic_links = []
            for a in soup.find_all("a", href=True):
                text = a.get_text(strip=True).lower()
                aria_label = a.get("aria-label")
                if text in GENERIC_LINK_TEXTS and not aria_label:
                    generic_links.append(text)

            if generic_links:
                issues.append(self._issue(
                    "warning",
                    f"Links with generic text ({len(generic_links)})",
                    f"{len(generic_links)} link(s) use non-descriptive text like 'click here' or 'read more'.",
                    url,
                    fix_suggestion="Use descriptive link text that explains the destination, or add aria-label.",
                ))

            # ── ARIA landmark roles ───────────────────────────────────────────
            has_main = soup.find(["main"]) or soup.find(attrs={"role": "main"})
            has_nav = soup.find(["nav"]) or soup.find(attrs={"role": "navigation"})
            has_header = soup.find(["header"]) or soup.find(attrs={"role": "banner"})

            if not has_main:
                issues.append(self._issue(
                    "warning", "Missing <main> landmark",
                    "Pages should have a <main> element so screen reader users can skip to main content.",
                    url, element="<body>",
                    fix_suggestion="Wrap the main content in a <main> element.",
                ))
            if not has_nav:
                issues.append(self._issue(
                    "info", "Missing <nav> landmark",
                    "Navigation should be wrapped in a <nav> element for landmark navigation.",
                    url, element="<body>",
                    fix_suggestion="Wrap navigation links in a <nav> element.",
                ))

            # ── Skip navigation link ──────────────────────────────────────────
            first_link = soup.find("a")
            if first_link:
                href = first_link.get("href", "")
                if not href.startswith("#"):
                    issues.append(self._issue(
                        "info", "Missing skip navigation link",
                        "A 'skip to main content' link helps keyboard users bypass navigation.",
                        url,
                        fix_suggestion='Add <a href="#main-content" class="sr-only">Skip to main content</a> as the first element in <body>.',
                    ))

            # ── Tabindex > 0 ──────────────────────────────────────────────────
            bad_tabindex = soup.find_all(attrs={"tabindex": re.compile(r"^[1-9]\d*$")})
            if bad_tabindex:
                issues.append(self._issue(
                    "warning",
                    f"Positive tabindex values ({len(bad_tabindex)})",
                    "tabindex > 0 creates an unpredictable tab order for keyboard users.",
                    url,
                    element=str(bad_tabindex[0])[:120],
                    fix_suggestion="Use tabindex='0' to include elements in natural tab order, or -1 to exclude.",
                ))

            # ── ARIA roles on wrong elements ──────────────────────────────────
            for el in soup.find_all(attrs={"role": True}):
                role = el.get("role", "")
                if role == "button" and el.name not in ("button", "a", "input", "div", "span"):
                    issues.append(self._issue(
                        "info", f"Potentially misused ARIA role: role='{role}'",
                        f"Element <{el.name}> has role='{role}'. Ensure it has keyboard event handlers.",
                        url, element=str(el)[:120],
                        fix_suggestion=f"Use a native <button> element or add keyboard event listeners to this element.",
                    ))

            # ── iframes: no title ─────────────────────────────────────────────
            for iframe in soup.find_all("iframe"):
                if not iframe.get("title") and not iframe.get("aria-label"):
                    issues.append(self._issue(
                        "warning", "iframe missing title attribute",
                        "iframes need a title attribute for screen reader users.",
                        url, element=str(iframe)[:120],
                        fix_suggestion='Add title="[descriptive name]" to the iframe.',
                    ))

        return issues
