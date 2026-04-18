"""
Celery tasks: scan orchestration, scheduling, cleanup.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from typing import Optional

from celery import Task
from celery.utils.log import get_task_logger

from celery_app import celery_app
from config import settings
from database import SessionLocal
from models import Scan, Issue as DBIssue, Page as DBPage, Schedule

logger = get_task_logger(__name__)


def _get_next_run(frequency: str) -> datetime:
    now = datetime.utcnow()
    if frequency == "daily":
        return now + timedelta(days=1)
    elif frequency == "weekly":
        return now + timedelta(weeks=1)
    elif frequency == "monthly":
        return now + timedelta(days=30)
    return now + timedelta(days=1)


@celery_app.task(bind=True, name="tasks.run_scan", max_retries=2, acks_late=True)
def run_scan(self: Task, scan_id: str) -> dict:
    """
    Main scan task. Crawls the site, runs all auditors,
    enriches with AI, saves results, sends notifications.
    """
    db = SessionLocal()
    try:
        scan = db.get(Scan, scan_id)
        if not scan:
            return {"error": "Scan not found"}

        scan.status = "running"
        scan.started_at = datetime.utcnow()
        scan.progress = 0
        db.commit()

        logger.info(f"Starting scan {scan_id} for {scan.url}")

        # ── Run the async crawl + audit ────────────────────────────────────────
        result = asyncio.get_event_loop().run_until_complete(
            _crawl_and_audit(scan, db)
        )

        scan.status = "completed"
        scan.completed_at = datetime.utcnow()
        scan.progress = 100
        scan.summary = result["summary"]
        scan.pages_crawled = result["pages_crawled"]
        db.commit()

        # ── Notifications ──────────────────────────────────────────────────────
        if scan.notify_email or scan.notify_slack:
            _send_notifications(scan, result["summary"])

        logger.info(f"Scan {scan_id} complete. {result['total_issues']} issues found.")
        return {"scan_id": scan_id, "total_issues": result["total_issues"]}

    except Exception as exc:
        logger.exception(f"Scan {scan_id} failed: {exc}")
        db.rollback()
        scan = db.get(Scan, scan_id)
        if scan:
            scan.status = "failed"
            scan.error_message = str(exc)[:1000]
            db.commit()
        raise self.retry(exc=exc, countdown=30)
    finally:
        db.close()


async def _crawl_and_audit(scan: Scan, db) -> dict:
    from crawler import Crawler
    from auditors import ALL_AUDITORS
    from ai_analyzer import AIAnalyzer

    crawled_count = {"n": 0}

    async def on_progress(crawled: int, total: int):
        crawled_count["n"] = crawled
        progress = min(50, int(crawled / max(total, 1) * 50))
        scan.progress = progress
        db.commit()

    crawler = Crawler(
        start_url=scan.url,
        max_pages=scan.max_pages,
        max_depth=scan.max_depth,
        use_playwright=scan.use_playwright,
        respect_robots_txt=scan.respect_robots_txt,
        on_progress=on_progress,
    )

    pages = await crawler.crawl()
    logger.info(f"Crawled {len(pages)} pages for scan {scan.id}")

    # Save pages to DB
    for p in pages:
        db_page = DBPage(
            scan_id=scan.id,
            url=p.url,
            status_code=p.status_code,
            title=_extract_title(p),
            depth=p.depth,
            response_time_ms=p.response_time_ms,
            content_type=p.headers.get("content-type", "")[:128],
            word_count=_count_words(p),
            is_internal=True,
        )
        db.add(db_page)
    db.commit()

    scan.progress = 55
    db.commit()

    # Run all auditors concurrently (CPU-bound ones in thread executor)
    all_issues = []
    for AuditorClass in ALL_AUDITORS:
        try:
            auditor = AuditorClass()
            issues = await asyncio.get_event_loop().run_in_executor(
                None, auditor.audit, pages
            )
            all_issues.extend(issues)
            logger.info(f"{auditor.label}: {len(issues)} issues")
        except Exception as exc:
            logger.error(f"Auditor {AuditorClass.name} failed: {exc}")

    scan.progress = 75
    db.commit()

    # AI enrichment (best-effort)
    try:
        analyzer = AIAnalyzer()
        if analyzer.is_available():
            all_issues = analyzer.enrich_issues(all_issues, scan.url)
    except Exception as exc:
        logger.warning(f"AI enrichment failed: {exc}")

    scan.progress = 85
    db.commit()

    # Save issues to DB
    for iss in all_issues:
        db_issue = DBIssue(
            scan_id=scan.id,
            page_url=iss.page_url or scan.url,
            category=iss.category,
            severity=iss.severity,
            title=iss.title[:256],
            description=iss.description,
            element=iss.element,
            fix_suggestion=iss.fix_suggestion,
            ai_suggestion=iss.ai_suggestion,
        )
        db.add(db_issue)
    db.commit()

    scan.progress = 92
    db.commit()

    # Generate summary
    try:
        analyzer = AIAnalyzer()
        summary = analyzer.generate_summary(scan.url, all_issues, len(pages))
    except Exception:
        summary = _fallback_summary(all_issues, len(pages))

    return {
        "summary": summary,
        "total_issues": len(all_issues),
        "pages_crawled": len(pages),
    }


def _extract_title(page) -> Optional[str]:
    if page.soup:
        tag = page.soup.find("title")
        if tag:
            return tag.get_text(strip=True)[:512]
    return None


def _count_words(page) -> Optional[int]:
    if page.soup:
        import re
        text = page.soup.get_text(separator=" ", strip=True)
        return len(re.findall(r"\b\w+\b", text))
    return None


def _fallback_summary(issues, pages_crawled: int) -> dict:
    by_sev: dict[str, int] = {"critical": 0, "warning": 0, "info": 0}
    by_cat: dict[str, int] = {}
    for iss in issues:
        by_sev[iss.severity] = by_sev.get(iss.severity, 0) + 1
        by_cat[iss.category] = by_cat.get(iss.category, 0) + 1
    score = max(0, min(100, 100 - by_sev["critical"] * 10 - by_sev["warning"] * 3))
    return {
        "overall_score": score,
        "headline": f"Found {len(issues)} issues ({by_sev['critical']} critical).",
        "top_priorities": [],
        "strengths": [],
        "estimated_fix_time": "Unknown",
        "executive_summary": f"Audit complete. {len(issues)} issues found across {pages_crawled} pages.",
        "total_issues": len(issues),
        "pages_crawled": pages_crawled,
        "by_category": by_cat,
        **by_sev,
    }


def _send_notifications(scan: Scan, summary: dict) -> None:
    from notifications import send_email_notification, send_slack_notification
    if scan.notify_email:
        send_email_notification(scan.notify_email, scan.url, scan.id, summary)
    if scan.notify_slack:
        send_slack_notification(scan.notify_slack, scan.url, scan.id, summary)


@celery_app.task(name="tasks.process_scheduled_scans")
def process_scheduled_scans() -> None:
    """Called by Celery Beat every 5 minutes to trigger due schedules."""
    db = SessionLocal()
    try:
        now = datetime.utcnow()
        due_schedules = (
            db.query(Schedule)
            .filter(Schedule.is_active == True)  # noqa: E712
            .filter(Schedule.next_run <= now)
            .all()
        )
        for sched in due_schedules:
            # Create a new scan
            new_scan = Scan(
                url=sched.url,
                max_pages=sched.max_pages,
                max_depth=sched.max_depth,
                use_playwright=sched.use_playwright,
                notify_email=sched.notify_email,
                notify_slack=sched.notify_slack,
                schedule_id=sched.id,
            )
            db.add(new_scan)
            db.flush()

            # Update schedule timing
            sched.last_run = now
            sched.next_run = _get_next_run(sched.frequency)
            db.commit()

            run_scan.delay(new_scan.id)
            logger.info(f"Triggered scheduled scan for {sched.url} (schedule {sched.id})")
    finally:
        db.close()
