"""
Security auditor: HTTPS, mixed content, security headers,
exposed sensitive files, information leakage.
"""
from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING
from urllib.parse import urlparse

import httpx

from .base import BaseAuditor, Issue
from crawler import USER_AGENT

if TYPE_CHECKING:
    from crawler import PageData

REQUIRED_HEADERS = {
    "strict-transport-security": (
        "critical",
        "Missing HTTP Strict Transport Security (HSTS)",
        "Without HSTS, browsers may connect over insecure HTTP. "
        "Add: Strict-Transport-Security: max-age=31536000; includeSubDomains",
        "Add Strict-Transport-Security header with max-age >= 31536000.",
    ),
    "x-content-type-options": (
        "warning",
        "Missing X-Content-Type-Options header",
        "Without this header, browsers may MIME-sniff responses, enabling attacks.",
        "Add: X-Content-Type-Options: nosniff",
    ),
    "x-frame-options": (
        "warning",
        "Missing X-Frame-Options header",
        "Without this header, the page can be embedded in iframes, enabling clickjacking.",
        "Add: X-Frame-Options: SAMEORIGIN (or use Content-Security-Policy frame-ancestors)",
    ),
    "referrer-policy": (
        "info",
        "Missing Referrer-Policy header",
        "Without Referrer-Policy, full URLs may be leaked in Referer headers.",
        "Add: Referrer-Policy: strict-origin-when-cross-origin",
    ),
    "permissions-policy": (
        "info",
        "Missing Permissions-Policy header",
        "Permissions-Policy controls access to browser features (camera, mic, etc.).",
        "Add a Permissions-Policy header restricting unused browser features.",
    ),
}

SENSITIVE_PATHS = [
    "/.env",
    "/.env.local",
    "/.env.production",
    "/.git/HEAD",
    "/.git/config",
    "/wp-config.php",
    "/config.php",
    "/.htaccess",
    "/.htpasswd",
    "/web.config",
    "/database.yml",
    "/config/database.yml",
    "/phpinfo.php",
    "/server-status",
    "/server-info",
    "/.DS_Store",
    "/backup.sql",
    "/dump.sql",
    "/debug.log",
    "/error.log",
]


class SecurityAuditor(BaseAuditor):
    name = "security"
    label = "Security"

    def audit(self, pages: list[PageData]) -> list[Issue]:
        if not pages:
            return []
        return asyncio.get_event_loop().run_until_complete(self._async_audit(pages))

    async def _async_audit(self, pages: list[PageData]) -> list[Issue]:
        issues: list[Issue] = []
        origin = f"{urlparse(pages[0].url).scheme}://{urlparse(pages[0].url).netloc}"

        # ── HTTPS check ───────────────────────────────────────────────────────
        if pages[0].url.startswith("http://"):
            issues.append(self._issue(
                "critical", "Site not using HTTPS",
                "The site is served over plain HTTP. All data is transmitted unencrypted.",
                pages[0].url,
                fix_suggestion="Obtain an SSL/TLS certificate (e.g., Let's Encrypt) and redirect all HTTP to HTTPS.",
            ))

        # ── Security headers (check on home page) ─────────────────────────────
        home_headers = {k.lower(): v for k, v in pages[0].headers.items()}

        for header, (severity, title, desc, fix) in REQUIRED_HEADERS.items():
            if header not in home_headers:
                if header == "strict-transport-security" and pages[0].url.startswith("http://"):
                    continue  # already flagged as no-HTTPS
                issues.append(self._issue(severity, title, desc, pages[0].url, fix_suggestion=fix))

        # ── CSP check ─────────────────────────────────────────────────────────
        csp = home_headers.get("content-security-policy", "")
        if not csp:
            issues.append(self._issue(
                "warning", "Missing Content-Security-Policy (CSP) header",
                "CSP prevents XSS attacks by controlling which resources the browser may load.",
                pages[0].url,
                fix_suggestion="Add a Content-Security-Policy header. Start with: default-src 'self'",
            ))
        elif "unsafe-inline" in csp:
            issues.append(self._issue(
                "warning", "CSP allows 'unsafe-inline'",
                "Allowing unsafe-inline in CSP significantly weakens XSS protection.",
                pages[0].url, element=f"Content-Security-Policy: {csp[:200]}",
                fix_suggestion="Replace 'unsafe-inline' with nonces or hashes in your CSP.",
            ))
        if csp and "unsafe-eval" in csp:
            issues.append(self._issue(
                "warning", "CSP allows 'unsafe-eval'",
                "'unsafe-eval' allows dynamic code execution which can be exploited.",
                pages[0].url, element=f"Content-Security-Policy: {csp[:200]}",
                fix_suggestion="Remove 'unsafe-eval' from your CSP.",
            ))

        # ── Server version disclosure ─────────────────────────────────────────
        server_header = home_headers.get("server", "")
        x_powered_by = home_headers.get("x-powered-by", "")
        import re
        if re.search(r"\d+\.\d+", server_header):
            issues.append(self._issue(
                "info", f"Server version disclosed: {server_header}",
                "The Server header reveals the software version, aiding targeted attacks.",
                pages[0].url,
                fix_suggestion="Configure the server to suppress or genericise the Server header.",
            ))
        if x_powered_by:
            issues.append(self._issue(
                "info", f"X-Powered-By header exposed: {x_powered_by}",
                "X-Powered-By reveals the technology stack.",
                pages[0].url, element=f"X-Powered-By: {x_powered_by}",
                fix_suggestion="Remove the X-Powered-By header in your server/framework configuration.",
            ))

        # ── Mixed content ─────────────────────────────────────────────────────
        if pages[0].url.startswith("https://"):
            for page in pages:
                if not page.soup:
                    continue
                for res in page.resources:
                    if res.url.startswith("http://"):
                        issues.append(self._issue(
                            "critical", f"Mixed content: {res.url}",
                            f"An HTTP resource is loaded on an HTTPS page. Browsers may block this.",
                            page.url, element=res.url,
                            fix_suggestion="Update the resource URL to use HTTPS.",
                        ))

        # ── Exposed sensitive files ───────────────────────────────────────────
        semaphore = asyncio.Semaphore(10)
        async with httpx.AsyncClient(
            follow_redirects=False,
            timeout=8,
            verify=False,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            async def probe(path: str):
                async with semaphore:
                    url = origin + path
                    try:
                        resp = await client.get(url)
                        if resp.status_code == 200 and len(resp.content) > 0:
                            preview = resp.text[:100].strip()
                            return path, preview
                    except Exception:
                        pass
                    return None

            probes = await asyncio.gather(*[probe(p) for p in SENSITIVE_PATHS])

        for result in probes:
            if result:
                path, preview = result
                issues.append(self._issue(
                    "critical", f"Exposed sensitive file: {path}",
                    f"The file {path} is publicly accessible and may contain credentials or configuration secrets. "
                    f"Preview: {preview[:80]}",
                    origin + path,
                    fix_suggestion=f"Block access to {path} via server configuration (deny all) and remove it from the web root.",
                ))

        # ── Cookies without Secure/HttpOnly ──────────────────────────────────
        for header_name, header_val in pages[0].headers.items():
            if header_name.lower() == "set-cookie":
                if "secure" not in header_val.lower() and pages[0].url.startswith("https"):
                    issues.append(self._issue(
                        "warning", "Cookie missing Secure flag",
                        f"Cookie set without Secure flag: {header_val[:120]}",
                        pages[0].url,
                        fix_suggestion="Add the Secure attribute to all cookies.",
                    ))
                if "httponly" not in header_val.lower():
                    issues.append(self._issue(
                        "warning", "Cookie missing HttpOnly flag",
                        f"Cookie set without HttpOnly flag: {header_val[:120]}",
                        pages[0].url,
                        fix_suggestion="Add the HttpOnly attribute to all cookies not accessed by JavaScript.",
                    ))

        # ── Sitemap and robots.txt ────────────────────────────────────────────
        async with httpx.AsyncClient(timeout=8, verify=False, headers={"User-Agent": USER_AGENT}) as client:
            for path, label in [("/robots.txt", "robots.txt"), ("/sitemap.xml", "sitemap.xml")]:
                try:
                    resp = await client.get(origin + path)
                    if resp.status_code != 200:
                        issues.append(self._issue(
                            "info", f"Missing {label}",
                            f"{label} not found at {origin + path} (HTTP {resp.status_code}).",
                            pages[0].url,
                            fix_suggestion=f"Create a {label} at {origin + path}.",
                        ))
                    elif path == "/robots.txt":
                        content = resp.text
                        if "Disallow: /" in content and "Allow: /" not in content:
                            issues.append(self._issue(
                                "warning", "robots.txt blocks all crawlers",
                                "robots.txt contains 'Disallow: /' which prevents all search engine crawling.",
                                pages[0].url, element="Disallow: /",
                                fix_suggestion="Review robots.txt and only disallow paths that should not be indexed.",
                            ))
                except Exception:
                    pass

        return issues
