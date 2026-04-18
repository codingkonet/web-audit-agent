from __future__ import annotations
import uuid
from datetime import datetime
from typing import Any, Optional, List
from sqlalchemy import String, Integer, Float, DateTime, Text, Boolean, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pydantic import BaseModel, HttpUrl
from database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


# ─── SQLAlchemy ORM Models ────────────────────────────────────────────────────

class Scan(Base):
    __tablename__ = "scans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    url: Mapped[str] = mapped_column(String(2048))
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending/running/completed/failed
    progress: Mapped[int] = mapped_column(Integer, default=0)
    pages_crawled: Mapped[int] = mapped_column(Integer, default=0)
    max_pages: Mapped[int] = mapped_column(Integer, default=50)
    max_depth: Mapped[int] = mapped_column(Integer, default=3)
    use_playwright: Mapped[bool] = mapped_column(Boolean, default=False)
    respect_robots_txt: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    schedule_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("schedules.id"), nullable=True)
    notify_email: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    notify_slack: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    issues: Mapped[List[Issue]] = relationship("Issue", back_populates="scan", cascade="all, delete-orphan")
    pages: Mapped[List[Page]] = relationship("Page", back_populates="scan", cascade="all, delete-orphan")


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    scan_id: Mapped[str] = mapped_column(String(36), ForeignKey("scans.id"))
    url: Mapped[str] = mapped_column(String(2048))
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    depth: Mapped[int] = mapped_column(Integer, default=0)
    response_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    content_type: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    word_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=True)

    scan: Mapped[Scan] = relationship("Scan", back_populates="pages")


class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    scan_id: Mapped[str] = mapped_column(String(36), ForeignKey("scans.id"))
    page_url: Mapped[str] = mapped_column(String(2048))
    category: Mapped[str] = mapped_column(String(64))       # broken_links/seo/performance/etc.
    severity: Mapped[str] = mapped_column(String(16))       # critical/warning/info
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str] = mapped_column(Text)
    element: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fix_suggestion: Mapped[str] = mapped_column(Text)
    ai_suggestion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    scan: Mapped[Scan] = relationship("Scan", back_populates="issues")


class Schedule(Base):
    __tablename__ = "schedules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    url: Mapped[str] = mapped_column(String(2048))
    frequency: Mapped[str] = mapped_column(String(16))  # daily/weekly/monthly
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    max_pages: Mapped[int] = mapped_column(Integer, default=50)
    max_depth: Mapped[int] = mapped_column(Integer, default=3)
    use_playwright: Mapped[bool] = mapped_column(Boolean, default=False)
    notify_email: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    notify_slack: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_run: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    next_run: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


# ─── Pydantic Schemas ─────────────────────────────────────────────────────────

class ScanCreate(BaseModel):
    url: str
    max_pages: int = 50
    max_depth: int = 3
    use_playwright: bool = False
    respect_robots_txt: bool = True
    notify_email: Optional[str] = None
    notify_slack: Optional[str] = None


class ScanOut(BaseModel):
    id: str
    url: str
    status: str
    progress: int
    pages_crawled: int
    max_pages: int
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    summary: Optional[dict]

    class Config:
        from_attributes = True


class IssueOut(BaseModel):
    id: str
    scan_id: str
    page_url: str
    category: str
    severity: str
    title: str
    description: str
    element: Optional[str]
    fix_suggestion: str
    ai_suggestion: Optional[str]

    class Config:
        from_attributes = True


class PageOut(BaseModel):
    id: str
    url: str
    status_code: Optional[int]
    title: Optional[str]
    depth: int
    response_time_ms: Optional[float]
    word_count: Optional[int]

    class Config:
        from_attributes = True


class ScheduleCreate(BaseModel):
    url: str
    frequency: str  # daily/weekly/monthly
    max_pages: int = 50
    max_depth: int = 3
    use_playwright: bool = False
    notify_email: Optional[str] = None
    notify_slack: Optional[str] = None


class ScheduleOut(BaseModel):
    id: str
    url: str
    frequency: str
    is_active: bool
    max_pages: int
    max_depth: int
    created_at: datetime
    last_run: Optional[datetime]
    next_run: Optional[datetime]
    notify_email: Optional[str]
    notify_slack: Optional[str]

    class Config:
        from_attributes = True


class DiffResult(BaseModel):
    scan_a_id: str
    scan_b_id: str
    new_issues: List[IssueOut]
    resolved_issues: List[IssueOut]
    persisting_issues: List[IssueOut]
    summary_a: Optional[dict]
    summary_b: Optional[dict]
