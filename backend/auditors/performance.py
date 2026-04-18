"""
Performance auditor: images, render-blocking resources,
lazy loading, DOM size, TTFB, compression.
"""
from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue

if TYPE_CHECKING:
    from crawler import PageData

RENDER_BLOCKING_THRESHOLD_MS = 500
DOM_WARN_THRESHOLD = 1500
DOM_CRITICAL_THRESHOLD = 3000
TTFB_WARN_MS = 600
TTFB_CRITICAL_MS = 1800
IMAGE_SIZE_WARN_KB = 200
IMAGE_SIZE_CRITICAL_KB = 500


class PerformanceAuditor(BaseAuditor):
    name = "performance"
    label = "Performance"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []

        for page in pages:
            if not page.soup or page.status_code != 200:
                continue
            soup = page.soup
            url = page.url

            # ── TTFB estimate from response time ──────────────────────────────
            ttfb = page.response_time_ms
            if ttfb > TTFB_CRITICAL_MS:
                issues.append(self._issue(
                    "critical", f"Slow TTFB: {ttfb:.0f}ms",
                    f"Time to first byte was {ttfb:.0f}ms (threshold: {TTFB_CRITICAL_MS}ms). "
                    "This significantly impacts user experience and Core Web Vitals.",
                    url,
                    fix_suggestion="Investigate server response time. Consider caching, CDN, or server upgrade.",
                ))
            elif ttfb > TTFB_WARN_MS:
                issues.append(self._issue(
                    "warning", f"Slow TTFB: {ttfb:.0f}ms",
                    f"Time to first byte was {ttfb:.0f}ms (threshold: {TTFB_WARN_MS}ms).",
                    url,
                    fix_suggestion="Enable server-side caching and consider a CDN.",
                ))

            # ── Compression ───────────────────────────────────────────────────
            content_encoding = page.headers.get("content-encoding", "")
            if not content_encoding:
                issues.append(self._issue(
                    "warning", "Missing HTTP compression",
                    "Response is not compressed (no Content-Encoding header). "
                    "Enabling gzip/br can reduce transfer size by 60–80%.",
                    url,
                    fix_suggestion="Enable gzip or Brotli compression on the web server (nginx: gzip on; Apache: mod_deflate).",
                ))

            # ── Cache headers ─────────────────────────────────────────────────
            cache_control = page.headers.get("cache-control", "")
            if not cache_control:
                issues.append(self._issue(
                    "info", "Missing Cache-Control header",
                    "No Cache-Control header found. Browsers cannot cache this page effectively.",
                    url,
                    fix_suggestion="Add Cache-Control headers (e.g., 'max-age=3600, public' for static pages).",
                ))

            # ── Render-blocking scripts ───────────────────────────────────────
            blocking_scripts = []
            for script in soup.find_all("script", src=True):
                if not script.get("defer") and not script.get("async") and not script.get("type") == "module":
                    src = script.get("src", "")
                    blocking_scripts.append(src)

            if blocking_scripts:
                issues.append(self._issue(
                    "warning",
                    f"Render-blocking scripts ({len(blocking_scripts)})",
                    f"{len(blocking_scripts)} synchronous script(s) block page rendering: "
                    f"{', '.join(blocking_scripts[:3])}{'...' if len(blocking_scripts) > 3 else ''}",
                    url,
                    element=f'<script src="{blocking_scripts[0]}">',
                    fix_suggestion="Add `defer` or `async` attribute to non-critical scripts.",
                ))

            # ── Render-blocking CSS ───────────────────────────────────────────
            blocking_css = []
            for link in soup.find_all("link", rel="stylesheet"):
                if not link.get("media") or link.get("media") == "all":
                    href = link.get("href", "")
                    if href and not href.startswith("data:"):
                        blocking_css.append(href)

            if len(blocking_css) > 3:
                issues.append(self._issue(
                    "info",
                    f"Many render-blocking stylesheets ({len(blocking_css)})",
                    f"{len(blocking_css)} CSS files loaded synchronously. Consider inlining critical CSS.",
                    url,
                    fix_suggestion="Inline critical CSS and load non-critical CSS asynchronously using rel='preload'.",
                ))

            # ── Images without width/height (CLS) ────────────────────────────
            cls_images = []
            for img in soup.find_all("img"):
                if not img.get("width") and not img.get("height"):
                    src = img.get("src", "")[:60]
                    if src and not src.startswith("data:"):
                        cls_images.append(src)

            if cls_images:
                issues.append(self._issue(
                    "warning",
                    f"Images missing width/height ({len(cls_images)})",
                    f"{len(cls_images)} image(s) have no width/height attributes, causing Cumulative Layout Shift.",
                    url,
                    element=f'<img src="{cls_images[0]}">',
                    fix_suggestion="Add explicit width and height attributes to all <img> tags to prevent layout shift.",
                ))

            # ── Missing lazy loading ──────────────────────────────────────────
            non_lazy_images = []
            for res in page.resources:
                if res.resource_type == "image" and not res.has_lazy_load:
                    non_lazy_images.append(res.url)

            if len(non_lazy_images) > 3:
                issues.append(self._issue(
                    "info",
                    f"Images without lazy loading ({len(non_lazy_images)})",
                    f"{len(non_lazy_images)} images load eagerly. Lazy loading saves bandwidth for below-fold images.",
                    url,
                    fix_suggestion='Add loading="lazy" to below-the-fold images.',
                ))

            # ── DOM size ──────────────────────────────────────────────────────
            dom_nodes = len(soup.find_all())
            if dom_nodes > DOM_CRITICAL_THRESHOLD:
                issues.append(self._issue(
                    "critical",
                    f"Excessive DOM size: {dom_nodes:,} nodes",
                    f"The DOM has {dom_nodes:,} elements. Chrome recommends fewer than {DOM_WARN_THRESHOLD:,}.",
                    url,
                    fix_suggestion="Reduce DOM complexity: virtualise long lists, remove hidden elements, simplify structure.",
                ))
            elif dom_nodes > DOM_WARN_THRESHOLD:
                issues.append(self._issue(
                    "warning",
                    f"Large DOM: {dom_nodes:,} nodes",
                    f"The DOM has {dom_nodes:,} elements, which can slow rendering and interaction.",
                    url,
                    fix_suggestion="Aim for fewer than 1,500 DOM elements. Remove unused markup.",
                ))

            # ── Missing resource hints ────────────────────────────────────────
            preloads = soup.find_all("link", rel="preload")
            dns_prefetches = soup.find_all("link", rel="dns-prefetch")
            if not preloads and not dns_prefetches and len(page.resources) > 5:
                issues.append(self._issue(
                    "info", "No resource hints found",
                    "No <link rel='preload'> or <link rel='dns-prefetch'> hints found. "
                    "Resource hints can significantly improve load times for critical assets.",
                    url,
                    fix_suggestion="Add <link rel='preload'> for critical fonts and CSS, and <link rel='dns-prefetch'> for third-party domains.",
                ))

            # ── Inline scripts (large) ────────────────────────────────────────
            large_inline = [
                s for s in soup.find_all("script")
                if not s.get("src") and len(s.get_text()) > 10000
            ]
            if large_inline:
                issues.append(self._issue(
                    "info",
                    f"Large inline scripts ({len(large_inline)})",
                    f"{len(large_inline)} inline <script> block(s) contain more than 10KB of code.",
                    url,
                    fix_suggestion="Move large inline scripts to external files so they can be cached.",
                ))

        return issues
