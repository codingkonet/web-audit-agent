"""
Broken Links & Resources auditor.
Checks all internal/external links and resources for HTTP errors,
redirect chains, and orphan pages.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import TYPE_CHECKING

from .base import BaseAuditor, Issue
from crawler import check_url_status

if TYPE_CHECKING:
    from crawler import PageData


class BrokenLinksAuditor(BaseAuditor):
    name = "broken_links"
    label = "Broken Links & Resources"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        return asyncio.get_event_loop().run_until_complete(self._async_audit(pages))

    async def _async_audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []
        internal_urls = {p.url for p in pages}

        # Build set of all unique URLs to check
        all_links: dict[str, list[str]] = defaultdict(list)   # url -> [source pages]
        all_resources: dict[str, list[str]] = defaultdict(list)

        for page in pages:
            if not page.soup:
                continue
            for link in page.links:
                all_links[link.url].append(page.url)
            for res in page.resources:
                all_resources[res.url].append(page.url)

        # Check all unique link URLs concurrently
        semaphore = asyncio.Semaphore(20)

        async def check(url: str) -> tuple[str, int, list[str]]:
            async with semaphore:
                status, chain = await check_url_status(url)
                return url, status, chain

        link_tasks = [check(u) for u in all_links]
        res_tasks = [check(u) for u in all_resources]

        link_results = await asyncio.gather(*link_tasks, return_exceptions=True)
        res_results = await asyncio.gather(*res_tasks, return_exceptions=True)

        for result in link_results:
            if isinstance(result, Exception):
                continue
            url, status, chain = result
            sources = all_links[url]
            page_url = sources[0] if sources else url

            if status == 0:
                issues.append(self._issue(
                    "critical",
                    f"Unreachable link: {url}",
                    f"The link could not be reached (connection error). Found on {len(sources)} page(s).",
                    page_url, element=f'<a href="{url}">',
                    fix_suggestion="Remove or update the broken link. Check if the target domain is still active.",
                ))
            elif status in (404, 410):
                issues.append(self._issue(
                    "critical",
                    f"Broken link (HTTP {status}): {url}",
                    f"Link returns HTTP {status}. Found on {len(sources)} page(s): {', '.join(sources[:3])}.",
                    page_url, element=f'<a href="{url}">',
                    fix_suggestion="Update the URL, set up a redirect, or remove the link.",
                ))
            elif 500 <= status < 600:
                issues.append(self._issue(
                    "critical",
                    f"Server error (HTTP {status}): {url}",
                    f"Link returns server error HTTP {status}.",
                    page_url, element=f'<a href="{url}">',
                    fix_suggestion="Investigate the server error at the target URL.",
                ))
            elif len(chain) > 3:
                issues.append(self._issue(
                    "warning",
                    f"Long redirect chain ({len(chain)} hops): {url}",
                    f"This URL redirects {len(chain)} times before resolving. Chains: {' → '.join(chain[:5])}.",
                    page_url, element=f'<a href="{url}">',
                    fix_suggestion="Update links to point directly to the final destination URL.",
                ))
            elif status in (301, 302, 307, 308) and len(chain) == 1:
                issues.append(self._issue(
                    "info",
                    f"Redirect (HTTP {status}): {url}",
                    f"Link permanently redirects. Update to use final URL for better performance.",
                    page_url, element=f'<a href="{url}">',
                    fix_suggestion=f"Update href to '{chain[-1]}' to skip the redirect.",
                ))

        for result in res_results:
            if isinstance(result, Exception):
                continue
            url, status, chain = result
            sources = all_resources[url]
            page_url = sources[0] if sources else url
            if status in (404, 410):
                issues.append(self._issue(
                    "critical",
                    f"Missing resource (HTTP {status}): {url}",
                    f"A page resource (image/script/stylesheet) returned HTTP {status}.",
                    page_url, element=url,
                    fix_suggestion="Fix or remove the broken resource reference.",
                ))
            elif status in range(500, 600):
                issues.append(self._issue(
                    "warning",
                    f"Resource server error (HTTP {status}): {url}",
                    f"Resource returned server error.",
                    page_url, element=url,
                    fix_suggestion="Investigate the server-side error for this resource.",
                ))

        # Orphan pages: crawled internal pages that no other page links to
        linked_urls: set[str] = set()
        for page in pages:
            for link in page.links:
                if link.is_internal:
                    linked_urls.add(link.url)

        start_url = pages[0].url if pages else ""
        for page in pages:
            if page.url != start_url and page.url not in linked_urls and page.is_internal if hasattr(page, "is_internal") else True:
                issues.append(self._issue(
                    "info",
                    f"Orphan page: {page.url}",
                    "This page has no internal links pointing to it, making it unreachable via navigation.",
                    page.url,
                    fix_suggestion="Add internal links to this page or include it in the sitemap.",
                ))

        return issues
