"""
PDF report generation using ReportLab.
"""
from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table,
    TableStyle, HRFlowable, PageBreak,
)

SEVERITY_COLORS = {
    "critical": colors.HexColor("#dc2626"),
    "warning": colors.HexColor("#d97706"),
    "info": colors.HexColor("#2563eb"),
}

CATEGORY_LABELS = {
    "broken_links": "Broken Links & Resources",
    "seo": "SEO",
    "performance": "Performance",
    "accessibility": "Accessibility",
    "security": "Security",
    "html_validity": "HTML/CSS Validity",
    "mobile": "Mobile Responsiveness",
    "content_quality": "Content Quality",
}


def generate_pdf_report(
    site_url: str,
    scan_id: str,
    summary: dict,
    issues: list[dict],
    pages: list[dict],
) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "Title", parent=styles["Title"], fontSize=24, textColor=colors.HexColor("#0f172a")
    )
    h2_style = ParagraphStyle(
        "H2", parent=styles["Heading2"], fontSize=16, textColor=colors.HexColor("#1e293b"),
        spaceAfter=6,
    )
    h3_style = ParagraphStyle(
        "H3", parent=styles["Heading3"], fontSize=13, textColor=colors.HexColor("#334155"),
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#475569"),
        leading=14,
    )
    small_style = ParagraphStyle(
        "Small", parent=styles["Normal"], fontSize=8, textColor=colors.HexColor("#94a3b8"),
    )

    story = []

    # ── Cover ─────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph("Web Audit Report", title_style))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(site_url, ParagraphStyle("URL", parent=body_style, textColor=colors.HexColor("#3b82f6"))))
    story.append(Paragraph(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}", small_style))
    story.append(Spacer(1, 0.5 * cm))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#e2e8f0")))
    story.append(Spacer(1, 0.5 * cm))

    # ── Score summary ─────────────────────────────────────────────────────────
    score = summary.get("overall_score", 0)
    critical = summary.get("critical", 0)
    warning = summary.get("warning", 0)
    info_count = summary.get("info", 0)
    total = summary.get("total_issues", 0)
    pages_crawled = summary.get("pages_crawled", 0)

    score_color = colors.HexColor("#22c55e" if score >= 80 else "#f59e0b" if score >= 50 else "#ef4444")

    summary_data = [
        ["Overall Score", "Critical", "Warnings", "Info", "Pages Crawled"],
        [
            Paragraph(f"<b>{score}/100</b>", ParagraphStyle("Score", parent=body_style, textColor=score_color, fontSize=14)),
            Paragraph(f"<b>{critical}</b>", ParagraphStyle("C", parent=body_style, textColor=SEVERITY_COLORS["critical"], fontSize=14)),
            Paragraph(f"<b>{warning}</b>", ParagraphStyle("W", parent=body_style, textColor=SEVERITY_COLORS["warning"], fontSize=14)),
            Paragraph(f"<b>{info_count}</b>", ParagraphStyle("I", parent=body_style, textColor=SEVERITY_COLORS["info"], fontSize=14)),
            Paragraph(f"<b>{pages_crawled}</b>", ParagraphStyle("P", parent=body_style, fontSize=14)),
        ],
    ]
    summary_table = Table(summary_data, colWidths=[3.2 * cm] * 5)
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f8fafc")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#64748b")),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white]),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.5 * cm))

    # ── Executive summary ─────────────────────────────────────────────────────
    exec_summary = summary.get("executive_summary", "")
    if exec_summary:
        story.append(Paragraph("Executive Summary", h2_style))
        story.append(Paragraph(exec_summary, body_style))
        story.append(Spacer(1, 0.4 * cm))

    # ── Top priorities ────────────────────────────────────────────────────────
    priorities = summary.get("top_priorities", [])
    if priorities:
        story.append(Paragraph("Top Priorities", h2_style))
        for i, p in enumerate(priorities, 1):
            story.append(Paragraph(f"{i}. {p}", body_style))
        story.append(Spacer(1, 0.4 * cm))

    # ── Issues by category ────────────────────────────────────────────────────
    story.append(PageBreak())
    story.append(Paragraph("Issues by Category", h2_style))

    from collections import defaultdict
    by_category: dict[str, list[dict]] = defaultdict(list)
    for issue in issues:
        by_category[issue["category"]].append(issue)

    for category, cat_issues in sorted(by_category.items()):
        label = CATEGORY_LABELS.get(category, category.replace("_", " ").title())
        story.append(Paragraph(f"{label} ({len(cat_issues)} issues)", h3_style))
        story.append(Spacer(1, 0.2 * cm))

        table_data = [["Severity", "Title", "URL", "Fix Suggestion"]]
        for iss in sorted(cat_issues, key=lambda x: ["critical", "warning", "info"].index(x["severity"])):
            sev_color = SEVERITY_COLORS.get(iss["severity"], colors.black)
            table_data.append([
                Paragraph(f'<font color="{sev_color.hexval() if hasattr(sev_color, "hexval") else "#000"}">'
                          f'<b>{iss["severity"].upper()}</b></font>', small_style),
                Paragraph(iss["title"][:80], body_style),
                Paragraph((iss["page_url"] or "")[:50], small_style),
                Paragraph((iss.get("ai_suggestion") or iss.get("fix_suggestion") or "")[:120], small_style),
            ])

        col_widths = [1.8 * cm, 5 * cm, 4.5 * cm, 5.5 * cm]
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t)
        story.append(Spacer(1, 0.6 * cm))

    # ── Crawled pages ─────────────────────────────────────────────────────────
    if pages:
        story.append(PageBreak())
        story.append(Paragraph("Crawled Pages", h2_style))
        pages_data = [["URL", "Status", "Title", "Response (ms)", "Words"]]
        for p in pages[:100]:
            pages_data.append([
                Paragraph((p.get("url") or "")[:60], small_style),
                str(p.get("status_code") or ""),
                Paragraph((p.get("title") or "")[:50], small_style),
                f"{p.get('response_time_ms', 0):.0f}",
                str(p.get("word_count") or ""),
            ])
        pt = Table(pages_data, colWidths=[6 * cm, 1.5 * cm, 4.5 * cm, 2.5 * cm, 2 * cm], repeatRows=1)
        pt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ALIGN", (0, 0), (-1, -1), "LEFT"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
            ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("FONTSIZE", (0, 1), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(pt)

    doc.build(story)
    buffer.seek(0)
    return buffer.read()
