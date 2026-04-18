"""
Mobile responsiveness auditor: viewport meta, overflow elements,
font sizes, tap target sizes.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData

MIN_TAP_TARGET_PX = 44
MIN_FONT_SIZE_PX = 12
MAX_FIXED_WIDTH_PX = 480


class MobileAuditor(BaseAuditor):
    name = "mobile"
    label = "Mobile Responsiveness"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []

        for page in pages:
            if not page.soup or page.status_code != 200:
                continue
            soup = page.soup
            url = page.url

            # ── Viewport meta tag ─────────────────────────────────────────────
            viewport = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
            if not viewport:
                issues.append(self._issue(
                    "critical", "Missing viewport meta tag",
                    "Without a viewport meta tag, mobile browsers render the page at desktop width.",
                    url, element="<head>",
                    fix_suggestion='Add <meta name="viewport" content="width=device-width, initial-scale=1"> to <head>.',
                ))
            else:
                content = viewport.get("content", "")
                if "user-scalable=no" in content or "maximum-scale=1" in content:
                    issues.append(self._issue(
                        "warning", "Viewport disables user scaling",
                        "Setting user-scalable=no or maximum-scale=1 prevents users from zooming, harming accessibility.",
                        url, element=str(viewport),
                        fix_suggestion="Remove user-scalable=no and maximum-scale restrictions to allow zoom.",
                    ))
                if "width=device-width" not in content:
                    issues.append(self._issue(
                        "warning", "Viewport missing width=device-width",
                        "Viewport is set but doesn't include width=device-width.",
                        url, element=str(viewport),
                        fix_suggestion='Set content="width=device-width, initial-scale=1".',
                    ))

            # ── Fixed-width elements (overflow) ───────────────────────────────
            fixed_width_elements = []
            for el in soup.find_all(style=True):
                style = el.get("style", "")
                match = re.search(r"width\s*:\s*(\d+)px", style)
                if match and int(match.group(1)) > MAX_FIXED_WIDTH_PX:
                    fixed_width_elements.append((el.name, int(match.group(1))))

            if fixed_width_elements:
                issues.append(self._issue(
                    "warning",
                    f"Fixed-width elements may overflow on mobile ({len(fixed_width_elements)})",
                    f"Elements with fixed pixel widths over {MAX_FIXED_WIDTH_PX}px may overflow on small screens: "
                    f"{', '.join(f'<{t}> {w}px' for t, w in fixed_width_elements[:5])}",
                    url,
                    fix_suggestion="Use max-width with percentage values (e.g., max-width: 100%) instead of fixed px widths.",
                ))

            # ── Small font sizes ──────────────────────────────────────────────
            small_fonts = []
            for el in soup.find_all(style=True):
                style = el.get("style", "")
                match = re.search(r"font-size\s*:\s*(\d+(?:\.\d+)?)px", style)
                if match and float(match.group(1)) < MIN_FONT_SIZE_PX:
                    small_fonts.append(float(match.group(1)))

            if small_fonts:
                issues.append(self._issue(
                    "warning",
                    f"Font size below {MIN_FONT_SIZE_PX}px ({len(small_fonts)} instance{'s' if len(small_fonts) > 1 else ''})",
                    f"Text smaller than {MIN_FONT_SIZE_PX}px is difficult to read on mobile: "
                    f"sizes found: {', '.join(f'{s}px' for s in set(small_fonts))}",
                    url,
                    fix_suggestion=f"Ensure all text is at least {MIN_FONT_SIZE_PX}px. Use relative units (rem/em) for scalability.",
                ))

            # ── Tap targets (inline-style based heuristic) ────────────────────
            small_targets = []
            for el in soup.find_all(["a", "button", "input", "select"]):
                style = el.get("style", "")
                w_match = re.search(r"width\s*:\s*(\d+)px", style)
                h_match = re.search(r"height\s*:\s*(\d+)px", style)
                if w_match and int(w_match.group(1)) < MIN_TAP_TARGET_PX:
                    small_targets.append(el.name)
                elif h_match and int(h_match.group(1)) < MIN_TAP_TARGET_PX:
                    small_targets.append(el.name)

            if small_targets:
                issues.append(self._issue(
                    "warning",
                    f"Small tap targets ({len(small_targets)})",
                    f"{len(small_targets)} interactive element(s) have widths/heights below {MIN_TAP_TARGET_PX}px. "
                    "This makes tapping difficult on mobile.",
                    url,
                    fix_suggestion=f"Set minimum width and height of {MIN_TAP_TARGET_PX}px for all interactive elements.",
                ))

            # ── Horizontal scroll indicator (table-based layouts) ────────────
            tables_no_responsive = []
            for table in soup.find_all("table"):
                style = table.get("style", "")
                classes = " ".join(table.get("class", []))
                if "overflow" not in style and "responsive" not in classes.lower():
                    width_match = re.search(r"width\s*:\s*(\d+)px", style)
                    if width_match and int(width_match.group(1)) > MAX_FIXED_WIDTH_PX:
                        tables_no_responsive.append(table)

            if tables_no_responsive:
                issues.append(self._issue(
                    "info",
                    f"Tables may cause horizontal scroll ({len(tables_no_responsive)})",
                    "Fixed-width tables can cause horizontal scrolling on mobile devices.",
                    url,
                    fix_suggestion="Wrap tables in a <div style='overflow-x:auto'> or use responsive table patterns.",
                ))

            # ── Apple touch icon ──────────────────────────────────────────────
            touch_icon = soup.find("link", rel=lambda r: r and "apple-touch-icon" in (r if isinstance(r, str) else " ".join(r)))
            if not touch_icon:
                issues.append(self._issue(
                    "info", "Missing Apple Touch Icon",
                    "No Apple Touch Icon found. When users add the site to their home screen, a default icon is shown.",
                    url,
                    fix_suggestion='Add <link rel="apple-touch-icon" href="/apple-touch-icon.png"> in <head>.',
                ))

            # ── Mobile-friendly meta (theme-color) ────────────────────────────
            theme_color = soup.find("meta", attrs={"name": "theme-color"})
            if not theme_color:
                issues.append(self._issue(
                    "info", "Missing theme-color meta tag",
                    "The theme-color meta tag customises the browser UI on mobile Chrome.",
                    url,
                    fix_suggestion='Add <meta name="theme-color" content="#yourBrandColor"> to <head>.',
                ))

        return issues
