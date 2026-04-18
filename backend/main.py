"""
FastAPI application — all HTTP and WebSocket endpoints.
"""
from __future__ import annotations

import json
import asyncio
from datetime import datetime, timedelta
from typing import Optional, List

from fastapi import FastAPI, Depends, HTTPException, WebSocket, WebSocketDisconnect, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import desc

from config import settings
from database import get_db, init_db
from models import (
    Scan, Issue as DBIssue, Page as DBPage, Schedule,
    ScanCreate, ScanOut, IssueOut, PageOut,
    ScheduleCreate, ScheduleOut, DiffResult,
)
from tasks import run_scan, _get_next_run

app = FastAPI(
    title="Web Audit Agent API",
    version="1.0.0",
    description="AI-powered website auditor",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    init_db()


# ─── WebSocket connection manager ─────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self._connections: dict[str, list[WebSocket]] = {}

    async def connect(self, scan_id: str, ws: WebSocket):
        await ws.accept()
        self._connections.setdefault(scan_id, []).append(ws)

    def disconnect(self, scan_id: str, ws: WebSocket):
        if scan_id in self._connections:
            self._connections[scan_id] = [w for w in self._connections[scan_id] if w != ws]

    async def broadcast(self, scan_id: str, data: dict):
        for ws in self._connections.get(scan_id, []):
            try:
                await ws.send_json(data)
            except Exception:
                pass


manager = ConnectionManager()


@app.websocket("/ws/scans/{scan_id}")
async def scan_ws(scan_id: str, websocket: WebSocket, db: Session = Depends(get_db)):
    """Real-time scan progress feed."""
    await manager.connect(scan_id, websocket)
    try:
        while True:
            scan = db.get(Scan, scan_id)
            if not scan:
                await websocket.send_json({"error": "Scan not found"})
                break
            payload = {
                "scan_id": scan_id,
                "status": scan.status,
                "progress": scan.progress,
                "pages_crawled": scan.pages_crawled,
            }
            await websocket.send_json(payload)
            if scan.status in ("completed", "failed"):
                break
            await asyncio.sleep(1.5)
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(scan_id, websocket)


# ─── Scans ─────────────────────────────────────────────────────────────────────

@app.post("/api/scans", response_model=ScanOut, status_code=201)
def create_scan(payload: ScanCreate, db: Session = Depends(get_db)):
    """Start a new website audit scan."""
    scan = Scan(
        url=str(payload.url),
        max_pages=payload.max_pages,
        max_depth=payload.max_depth,
        use_playwright=payload.use_playwright,
        respect_robots_txt=payload.respect_robots_txt,
        notify_email=payload.notify_email,
        notify_slack=payload.notify_slack,
    )
    db.add(scan)
    db.commit()
    db.refresh(scan)
    run_scan.delay(scan.id)
    return scan


@app.get("/api/scans", response_model=List[ScanOut])
def list_scans(
    skip: int = 0,
    limit: int = 20,
    db: Session = Depends(get_db),
):
    return (
        db.query(Scan)
        .order_by(desc(Scan.created_at))
        .offset(skip)
        .limit(limit)
        .all()
    )


@app.get("/api/scans/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: str, db: Session = Depends(get_db)):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    return scan


@app.delete("/api/scans/{scan_id}", status_code=204)
def delete_scan(scan_id: str, db: Session = Depends(get_db)):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    db.delete(scan)
    db.commit()


# ─── Issues ────────────────────────────────────────────────────────────────────

@app.get("/api/scans/{scan_id}/issues", response_model=List[IssueOut])
def get_issues(
    scan_id: str,
    category: Optional[str] = None,
    severity: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")

    q = db.query(DBIssue).filter(DBIssue.scan_id == scan_id)
    if category:
        q = q.filter(DBIssue.category == category)
    if severity:
        q = q.filter(DBIssue.severity == severity)
    return q.order_by(
        DBIssue.severity.in_(["critical"]).desc(),
        DBIssue.category,
    ).offset(skip).limit(limit).all()


# ─── Pages ─────────────────────────────────────────────────────────────────────

@app.get("/api/scans/{scan_id}/pages", response_model=List[PageOut])
def get_pages(
    scan_id: str,
    skip: int = 0,
    limit: int = 200,
    db: Session = Depends(get_db),
):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    return (
        db.query(DBPage)
        .filter(DBPage.scan_id == scan_id)
        .offset(skip).limit(limit).all()
    )


# ─── Full JSON report ──────────────────────────────────────────────────────────

@app.get("/api/scans/{scan_id}/report")
def get_report(scan_id: str, db: Session = Depends(get_db)):
    """Return the full structured JSON audit report."""
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")

    issues = db.query(DBIssue).filter(DBIssue.scan_id == scan_id).all()
    pages = db.query(DBPage).filter(DBPage.scan_id == scan_id).all()

    by_category: dict[str, list] = {}
    for iss in issues:
        by_category.setdefault(iss.category, []).append({
            "id": iss.id,
            "severity": iss.severity,
            "title": iss.title,
            "description": iss.description,
            "page_url": iss.page_url,
            "element": iss.element,
            "fix_suggestion": iss.fix_suggestion,
            "ai_suggestion": iss.ai_suggestion,
        })

    return {
        "scan_id": scan_id,
        "url": scan.url,
        "status": scan.status,
        "created_at": scan.created_at.isoformat(),
        "completed_at": scan.completed_at.isoformat() if scan.completed_at else None,
        "pages_crawled": scan.pages_crawled,
        "summary": scan.summary,
        "issues_by_category": by_category,
        "pages": [
            {
                "url": p.url,
                "status_code": p.status_code,
                "title": p.title,
                "depth": p.depth,
                "response_time_ms": p.response_time_ms,
                "word_count": p.word_count,
            }
            for p in pages
        ],
    }


# ─── PDF export ────────────────────────────────────────────────────────────────

@app.post("/api/scans/{scan_id}/export")
def export_pdf(scan_id: str, db: Session = Depends(get_db)):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(404, "Scan not found")
    if scan.status != "completed":
        raise HTTPException(400, "Scan not yet completed")

    from pdf_generator import generate_pdf_report

    issues = db.query(DBIssue).filter(DBIssue.scan_id == scan_id).all()
    pages = db.query(DBPage).filter(DBPage.scan_id == scan_id).all()

    pdf_bytes = generate_pdf_report(
        site_url=scan.url,
        scan_id=scan_id,
        summary=scan.summary or {},
        issues=[
            {
                "category": i.category,
                "severity": i.severity,
                "title": i.title,
                "description": i.description,
                "page_url": i.page_url,
                "element": i.element,
                "fix_suggestion": i.fix_suggestion,
                "ai_suggestion": i.ai_suggestion,
            }
            for i in issues
        ],
        pages=[
            {
                "url": p.url,
                "status_code": p.status_code,
                "title": p.title,
                "response_time_ms": p.response_time_ms,
                "word_count": p.word_count,
            }
            for p in pages
        ],
    )

    filename = f"audit-{scan.url.replace('https://', '').replace('http://', '').replace('/', '-')[:50]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── Diff between scans ────────────────────────────────────────────────────────

@app.get("/api/scans/{scan_a}/diff/{scan_b}", response_model=DiffResult)
def diff_scans(scan_a: str, scan_b: str, db: Session = Depends(get_db)):
    a = db.get(Scan, scan_a)
    b = db.get(Scan, scan_b)
    if not a or not b:
        raise HTTPException(404, "One or both scans not found")

    issues_a = db.query(DBIssue).filter(DBIssue.scan_id == scan_a).all()
    issues_b = db.query(DBIssue).filter(DBIssue.scan_id == scan_b).all()

    # Use (category, title, page_url) as fingerprint
    def fingerprint(iss):
        return (iss.category, iss.title[:80], iss.page_url)

    fp_a = {fingerprint(i): i for i in issues_a}
    fp_b = {fingerprint(i): i for i in issues_b}

    new_issues = [fp_b[k] for k in fp_b if k not in fp_a]
    resolved = [fp_a[k] for k in fp_a if k not in fp_b]
    persisting = [fp_b[k] for k in fp_b if k in fp_a]

    return DiffResult(
        scan_a_id=scan_a,
        scan_b_id=scan_b,
        new_issues=[IssueOut.model_validate(i) for i in new_issues],
        resolved_issues=[IssueOut.model_validate(i) for i in resolved],
        persisting_issues=[IssueOut.model_validate(i) for i in persisting],
        summary_a=a.summary,
        summary_b=b.summary,
    )


# ─── Schedules ─────────────────────────────────────────────────────────────────

@app.post("/api/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(payload: ScheduleCreate, db: Session = Depends(get_db)):
    if payload.frequency not in ("daily", "weekly", "monthly"):
        raise HTTPException(400, "frequency must be daily, weekly, or monthly")
    sched = Schedule(
        url=str(payload.url),
        frequency=payload.frequency,
        max_pages=payload.max_pages,
        max_depth=payload.max_depth,
        use_playwright=payload.use_playwright,
        notify_email=payload.notify_email,
        notify_slack=payload.notify_slack,
        next_run=_get_next_run(payload.frequency),
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return sched


@app.get("/api/schedules", response_model=List[ScheduleOut])
def list_schedules(db: Session = Depends(get_db)):
    return db.query(Schedule).order_by(desc(Schedule.created_at)).all()


@app.patch("/api/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(
    schedule_id: str,
    is_active: Optional[bool] = None,
    frequency: Optional[str] = None,
    notify_email: Optional[str] = None,
    db: Session = Depends(get_db),
):
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(404, "Schedule not found")
    if is_active is not None:
        sched.is_active = is_active
    if frequency and frequency in ("daily", "weekly", "monthly"):
        sched.frequency = frequency
        sched.next_run = _get_next_run(frequency)
    if notify_email is not None:
        sched.notify_email = notify_email
    db.commit()
    db.refresh(sched)
    return sched


@app.delete("/api/schedules/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: str, db: Session = Depends(get_db)):
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(404, "Schedule not found")
    db.delete(sched)
    db.commit()


# ─── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok", "time": datetime.utcnow().isoformat()}
