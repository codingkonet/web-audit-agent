"""
Web crawler using httpx (fast async HTTP) + BeautifulSoup.
Optionally renders JS via Playwright for SPAs.
"""
from __future__ import annotations

import asyncio
import time
import re
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from config import settings

USER_AGENT = (
    "Mozilla/5.0 (compatible; WebAuditBot/1.0; +https://webaudit.app/bot)"
)

SKIP_EXTENSIONS = {
    ".pdf", ".zip", ".tar", ".gz", ".rar", ".7z",
    ".exe", ".dmg", ".mp4", ".mp3", ".avi", ".mov",
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg",
    ".ico", ".woff", ".woff2", ".ttf", ".eot",
}


@dataclass
class Resource:
    url: str
    resource_type: str   # image / script / stylesheet / iframe / other
    has_lazy_load: bool = False
    size_bytes: Optional[int] = None


@dataclass
class Link:
    url: str
    text: str
    is_internal: bool
    rel: list[str] = field(default_factory=list)


@dataclass
class PageData:
    url: str
    final_url: str          # after redirects
    html: str
    soup: Optional[BeautifulSoup]
    status_code: int
    headers: dict
    response_time_ms: float
    redirect_chain: list[str]
    resources: list[Resource]
    links: list[Link]
    depth: int
    error: Optional[str] = None


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    # strip fragment, normalize scheme
    return urlunparse(parsed._replace(fragment=""))


def _is_same_domain(url: str, base: str) -> bool:
    return urlparse(url).netloc == urlparse(base).netloc


def _skip_url(url: str) -> bool:
    parsed = urlparse(url)
    path = parsed.path.lower()
    return any(path.endswith(ext) for ext in SKIP_EXTENSIONS)


def _extract_links(soup: BeautifulSoup, base_url: str, origin: str) -> list[Link]:
    links: list[Link] = []
    for tag in soup.find_all("a", href=True):
        href = tag["href"].strip()
        if not href or href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        abs_url = _normalize_url(urljoin(base_url, href))
        if not abs_url.startswith(("http://", "https://")):
            continue
        links.append(Link(
            url=abs_url,
            text=(tag.get_text(strip=True) or "")[:200],
            is_internal=_is_same_domain(abs_url, origin),
            rel=tag.get("rel", []),
        ))
    return links


def _extract_resources(soup: BeautifulSoup, base_url: str) -> list[Resource]:
    resources: list[Resource] = []

    for img in soup.find_all("img", src=True):
        src = img["src"].strip()
        if not src or src.startswith("data:"):
            continue
        resources.append(Resource(
            url=_normalize_url(urljoin(base_url, src)),
            resource_type="image",
            has_lazy_load=img.get("loading") == "lazy",
        ))

    for script in soup.find_all("script", src=True):
        resources.append(Resource(
            url=_normalize_url(urljoin(base_url, script["src"])),
            resource_type="script",
        ))

    for link_tag in soup.find_all("link", rel=True):
        rels = link_tag.get("rel", [])
        if "stylesheet" in rels and link_tag.get("href"):
            resources.append(Resource(
                url=_normalize_url(urljoin(base_url, link_tag["href"])),
                resource_type="stylesheet",
            ))

    for iframe in soup.find_all("iframe", src=True):
        resources.append(Resource(
            url=_normalize_url(urljoin(base_url, iframe["src"])),
            resource_type="iframe",
        ))

    return resources


class RobotsCache:
    def __init__(self):
        self._cache: dict[str, RobotFileParser] = {}

    def is_allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._cache:
            rp = RobotFileParser()
            rp.set_url(f"{origin}/robots.txt")
            try:
                rp.read()
            except Exception:
                pass
            self._cache[origin] = rp
        return self._cache[origin].can_fetch(USER_AGENT, url)


class Crawler:
    def __init__(
        self,
        start_url: str,
        max_pages: int = 50,
        max_depth: int = 3,
        use_playwright: bool = False,
        respect_robots_txt: bool = True,
        on_progress=None,  # async callable(crawled, total)
    ):
        self.start_url = _normalize_url(start_url)
        self.origin = f"{urlparse(self.start_url).scheme}://{urlparse(self.start_url).netloc}"
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.use_playwright = use_playwright
        self.respect_robots_txt = respect_robots_txt
        self.on_progress = on_progress
        self.robots = RobotsCache()

        self._visited: set[str] = set()
        self._queue: asyncio.Queue = asyncio.Queue()
        self._results: list[PageData] = []

    async def crawl(self) -> list[PageData]:
        await self._queue.put((self.start_url, 0))

        limits = httpx.Limits(
            max_connections=settings.MAX_CONCURRENT_REQUESTS,
            max_keepalive_connections=settings.MAX_CONCURRENT_REQUESTS,
        )
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"}
        timeout = httpx.Timeout(settings.REQUEST_TIMEOUT_SECONDS)

        async with httpx.AsyncClient(
            follow_redirects=True,
            headers=headers,
            timeout=timeout,
            limits=limits,
            verify=False,  # allow self-signed certs (will flag in security audit)
        ) as client:
            semaphore = asyncio.Semaphore(settings.MAX_CONCURRENT_REQUESTS)
            tasks = []

            while not self._queue.empty() or tasks:
                while not self._queue.empty() and len(self._results) + len(tasks) < self.max_pages:
                    url, depth = await self._queue.get()
                    if url in self._visited:
                        continue
                    if depth > self.max_depth:
                        continue
                    if self.respect_robots_txt and not self.robots.is_allowed(url):
                        continue
                    self._visited.add(url)
                    task = asyncio.create_task(self._fetch(client, semaphore, url, depth))
                    tasks.append(task)

                if tasks:
                    done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    tasks = list(pending)
                    for t in done:
                        page = t.result()
                        if page:
                            self._results.append(page)
                            if self.on_progress:
                                await self.on_progress(len(self._results), self.max_pages)
                            # enqueue internal links
                            if page.depth < self.max_depth:
                                for link in page.links:
                                    if link.is_internal and link.url not in self._visited:
                                        if not _skip_url(link.url):
                                            await self._queue.put((link.url, page.depth + 1))
                else:
                    break

        return self._results

    async def _fetch(
        self,
        client: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        url: str,
        depth: int,
    ) -> Optional[PageData]:
        async with semaphore:
            start = time.monotonic()
            redirect_chain: list[str] = []
            try:
                if self.use_playwright:
                    html, status, headers, final_url = await self._playwright_fetch(url)
                    redirect_chain = []
                else:
                    resp = await client.get(url)
                    html = resp.text
                    status = resp.status_code
                    headers = dict(resp.headers)
                    final_url = str(resp.url)
                    redirect_chain = [str(r.url) for r in resp.history]

                elapsed_ms = (time.monotonic() - start) * 1000
                content_type = headers.get("content-type", "")

                if "text/html" not in content_type:
                    return PageData(
                        url=url, final_url=final_url, html="",
                        soup=None, status_code=status,
                        headers=headers, response_time_ms=elapsed_ms,
                        redirect_chain=redirect_chain,
                        resources=[], links=[], depth=depth,
                    )

                soup = BeautifulSoup(html, "lxml")
                links = _extract_links(soup, final_url, self.origin)
                resources = _extract_resources(soup, final_url)

                return PageData(
                    url=url, final_url=final_url, html=html, soup=soup,
                    status_code=status, headers=headers,
                    response_time_ms=elapsed_ms, redirect_chain=redirect_chain,
                    resources=resources, links=links, depth=depth,
                )

            except Exception as exc:
                elapsed_ms = (time.monotonic() - start) * 1000
                return PageData(
                    url=url, final_url=url, html="", soup=None,
                    status_code=0, headers={}, response_time_ms=elapsed_ms,
                    redirect_chain=[], resources=[], links=[], depth=depth,
                    error=str(exc),
                )

    async def _playwright_fetch(self, url: str) -> tuple[str, int, dict, str]:
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            browser = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            context = await browser.new_context(user_agent=USER_AGENT)
            page = await context.new_page()
            response = await page.goto(url, wait_until="networkidle", timeout=30000)
            html = await page.content()
            status = response.status if response else 0
            headers = dict(response.headers) if response else {}
            final_url = page.url
            await browser.close()
        return html, status, headers, final_url


async def check_url_status(url: str) -> tuple[int, list[str]]:
    """Quick check of a single URL — returns (status_code, redirect_chain)."""
    headers = {"User-Agent": USER_AGENT}
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=10, verify=False) as client:
            resp = await client.head(url, headers=headers)
            chain = [str(r.url) for r in resp.history]
            if resp.status_code == 405:
                resp = await client.get(url, headers=headers)
                chain = [str(r.url) for r in resp.history]
            return resp.status_code, chain
    except Exception:
        return 0, []
