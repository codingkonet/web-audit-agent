"""
SEO auditor: meta titles/descriptions, headings, alt text,
canonical tags, Open Graph, Twitter Cards, structured data.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData


class SEOAuditor(BaseAuditor):
    name = "seo"
    label = "SEO"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []
        titles: Counter = Counter()
        descs: Counter = Counter()

        html_pages = [p for p in pages if p.soup and p.status_code == 200]

        for page in html_pages:
            soup = page.soup
            url = page.url

            # ── Title tag ────────────────────────────────────────────────────
            title_tag = soup.find("title")
            if not title_tag or not title_tag.get_text(strip=True):
                issues.append(self._issue(
                    "critical", "Missing <title> tag",
                    "Page has no <title> tag. Search engines use this as the primary page label.",
                    url, element="<head>",
                    fix_suggestion="Add a descriptive <title> tag (50–60 characters).",
                ))
            else:
                title_text = title_tag.get_text(strip=True)
                titles[title_text] += 1
                if len(title_text) < 30:
                    issues.append(self._issue(
                        "warning", "Title tag too short",
                        f"Title is only {len(title_text)} characters. Aim for 50–60.",
                        url, element=f"<title>{title_text}</title>",
                        fix_suggestion="Expand the title to be more descriptive (50–60 characters).",
                    ))
                elif len(title_text) > 70:
                    issues.append(self._issue(
                        "warning", "Title tag too long",
                        f"Title is {len(title_text)} characters and may be truncated in SERPs.",
                        url, element=f"<title>{title_text[:70]}...</title>",
                        fix_suggestion="Shorten the title to 60–70 characters maximum.",
                    ))

            # ── Meta description ──────────────────────────────────────────────
            meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
            if not meta_desc or not meta_desc.get("content", "").strip():
                issues.append(self._issue(
                    "warning", "Missing meta description",
                    "No meta description found. Search engines often display this in results.",
                    url, element='<meta name="description">',
                    fix_suggestion="Add a <meta name=\"description\" content=\"...\"> tag (120–160 characters).",
                ))
            else:
                desc_text = meta_desc["content"].strip()
                descs[desc_text] += 1
                if len(desc_text) < 70:
                    issues.append(self._issue(
                        "info", "Meta description too short",
                        f"Description is only {len(desc_text)} characters.",
                        url, element=f'<meta name="description" content="{desc_text[:80]}...">',
                        fix_suggestion="Expand to 120–160 characters for better SERP snippets.",
                    ))
                elif len(desc_text) > 165:
                    issues.append(self._issue(
                        "info", "Meta description too long",
                        f"Description is {len(desc_text)} characters and may be truncated.",
                        url, element=f'<meta name="description" content="{desc_text[:80]}...">',
                        fix_suggestion="Shorten to under 160 characters.",
                    ))

            # ── H1 tag ────────────────────────────────────────────────────────
            h1_tags = soup.find_all("h1")
            if not h1_tags:
                issues.append(self._issue(
                    "critical", "Missing H1 tag",
                    "No <h1> tag found. Every page should have exactly one H1.",
                    url, element="<body>",
                    fix_suggestion="Add one <h1> tag that summarises the page content.",
                ))
            elif len(h1_tags) > 1:
                issues.append(self._issue(
                    "warning", f"Multiple H1 tags ({len(h1_tags)})",
                    "Having more than one H1 dilutes SEO signals.",
                    url, element="; ".join(f"<h1>{h.get_text(strip=True)[:60]}</h1>" for h in h1_tags[:3]),
                    fix_suggestion="Keep exactly one <h1> per page. Demote others to <h2> or lower.",
                ))

            # ── Heading hierarchy ─────────────────────────────────────────────
            heading_levels = [int(tag.name[1]) for tag in soup.find_all(re.compile(r"^h[1-6]$"))]
            for i in range(1, len(heading_levels)):
                if heading_levels[i] - heading_levels[i - 1] > 1:
                    issues.append(self._issue(
                        "warning", "Skipped heading level",
                        f"Heading jumps from H{heading_levels[i-1]} to H{heading_levels[i]}.",
                        url,
                        fix_suggestion="Use sequential heading levels (H1→H2→H3) without skipping.",
                    ))
                    break  # report once per page

            # ── Image alt text ────────────────────────────────────────────────
            for img in soup.find_all("img"):
                src = img.get("src", "")[:80]
                alt = img.get("alt")
                if alt is None:
                    issues.append(self._issue(
                        "warning", "Image missing alt attribute",
                        "All <img> elements need an alt attribute for accessibility and SEO.",
                        url, element=f'<img src="{src}">',
                        fix_suggestion='Add alt="" for decorative images or a descriptive alt for content images.',
                    ))
                elif alt.strip() == "" and img.get("role") != "presentation":
                    pass  # empty alt is OK for decorative images

            # ── Canonical tag ─────────────────────────────────────────────────
            canonical = soup.find("link", attrs={"rel": "canonical"})
            if not canonical or not canonical.get("href"):
                issues.append(self._issue(
                    "warning", "Missing canonical tag",
                    "No canonical tag found. This can cause duplicate content issues.",
                    url, element='<head>',
                    fix_suggestion=f'Add <link rel="canonical" href="{url}"> in the <head>.',
                ))

            # ── Open Graph ────────────────────────────────────────────────────
            og_title = soup.find("meta", property="og:title")
            og_desc = soup.find("meta", property="og:description")
            og_image = soup.find("meta", property="og:image")
            missing_og = [t for t, v in [("og:title", og_title), ("og:description", og_desc), ("og:image", og_image)] if not v]
            if missing_og:
                issues.append(self._issue(
                    "info", f"Missing Open Graph tags: {', '.join(missing_og)}",
                    "Open Graph tags control how the page appears when shared on social media.",
                    url, element="<head>",
                    fix_suggestion=f"Add the missing OG tags: {', '.join(f'<meta property=\"{t}\" content=\"...\">' for t in missing_og)}",
                ))

            # ── Twitter Card ──────────────────────────────────────────────────
            twitter_card = soup.find("meta", attrs={"name": "twitter:card"})
            if not twitter_card:
                issues.append(self._issue(
                    "info", "Missing Twitter Card meta tags",
                    "Twitter Card tags improve how the page appears when shared on Twitter/X.",
                    url, element="<head>",
                    fix_suggestion='Add <meta name="twitter:card" content="summary_large_image"> and related tags.',
                ))

        # ── Duplicate titles across site ──────────────────────────────────────
        for title_text, count in titles.items():
            if count > 1:
                issues.append(self._issue(
                    "warning", f"Duplicate title tag on {count} pages",
                    f"The title \"{title_text[:60]}\" appears on {count} pages.",
                    pages[0].url if pages else "",
                    fix_suggestion="Each page should have a unique, descriptive title tag.",
                ))

        # ── Duplicate meta descriptions ───────────────────────────────────────
        for desc_text, count in descs.items():
            if count > 1:
                issues.append(self._issue(
                    "info", f"Duplicate meta description on {count} pages",
                    f"The same description appears on {count} pages.",
                    pages[0].url if pages else "",
                    fix_suggestion="Write unique meta descriptions for each page.",
                ))

        return issues
