"""
Design report PDF export — a real, downloadable, shareable file (not the
browser's own print-to-PDF, which depends on the viewer having the app
open). Pure-Python: reportlab + svglib, no system packages (no Cairo/Pango,
unlike WeasyPrint/wkhtmltopdf) — svglib converts the EXACT SAME floor-plan
SVG string ai/visualization/floorplan.py already generates into a ReportLab
Drawing, so the report shows the real, authoritative layout, not a second
reimplementation of it.

Takes plain dicts (the same shapes backend/api/design.py already builds for
the JSON API), not ORM objects — keeps this module testable without a DB.
"""
from __future__ import annotations

import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from svglib.svglib import svg2rlg

ACCENT = colors.HexColor("#6a5bf5")
MUTED = colors.HexColor("#6b7084")
BORDER = colors.HexColor("#d7d7ea")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("ReportTitle", parent=base["Title"], textColor=ACCENT, fontSize=22, spaceAfter=4),
        "subtitle": ParagraphStyle("ReportSubtitle", parent=base["Normal"], textColor=MUTED, fontSize=11, spaceAfter=18),
        "h2": ParagraphStyle("ReportH2", parent=base["Heading2"], textColor=colors.HexColor("#171923"), spaceBefore=16, spaceAfter=8),
        "body": ParagraphStyle("ReportBody", parent=base["Normal"], fontSize=9.5, leading=13),
        "muted": ParagraphStyle("ReportMuted", parent=base["Normal"], fontSize=9, textColor=MUTED, leading=12),
        "disclosure": ParagraphStyle("ReportDisclosure", parent=base["Normal"], fontSize=8.5, textColor=MUTED, leading=11, spaceBefore=10),
    }


def _svg_drawing(svg_text: str, max_width: float):
    """Parses the SVG string (already-trusted, server-generated — see
    ai/visualization/floorplan.py's own escaping) into a ReportLab Drawing,
    scaled to fit max_width while preserving aspect ratio."""
    drawing = svg2rlg(io.StringIO(svg_text))
    if drawing.width and drawing.height:
        scale = min(1.0, max_width / drawing.width)
        drawing.scale(scale, scale)
        drawing.width *= scale
        drawing.height *= scale
    return drawing


def generate_report_pdf(
    *,
    session_info: dict,
    recommendation: dict | None,
    floorplan_svg: str | None,
    is_sample_room: bool,
) -> bytes:
    """Returns the PDF's raw bytes. `session_info` needs: title, room_type,
    preferred_style, preferred_colors, budget, currency. `recommendation`
    (optional — None if nothing generated yet) is the same shape
    backend/api/design.py's _recommendation_dict produces."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
    )
    s = _styles()
    story = []

    title = session_info.get("title") or (session_info.get("room_type") or "Design").replace("_", " ").title()
    story.append(Paragraph("VisionDecor — Design Report", s["title"]))
    story.append(Paragraph(title, s["subtitle"]))

    summary_rows = [
        ["Room type", (session_info.get("room_type") or "—").replace("_", " ").title()],
        ["Preferred style", session_info.get("preferred_style") or "—"],
        ["Preferred colours", ", ".join(session_info.get("preferred_colors") or []) or "—"],
        ["Budget", f"{session_info.get('currency', 'INR')} {session_info.get('budget'):,.0f}" if session_info.get("budget") else "—"],
    ]
    summary_table = Table(summary_rows, colWidths=[4 * cm, 11 * cm])
    summary_table.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("TEXTCOLOR", (0, 0), (0, -1), MUTED),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(summary_table)

    if is_sample_room:
        story.append(Paragraph(
            "Sample room — this design used labeled demo data, not a real analyzed photo (decision D022).",
            s["disclosure"],
        ))

    story.append(HRFlowable(width="100%", color=BORDER, spaceBefore=12, spaceAfter=12))

    if recommendation is not None:
        within = recommendation["within_budget"]
        status = "within budget" if within else "over budget"
        story.append(Paragraph(
            f"Total: {session_info.get('currency', 'INR')} {recommendation['total_cost']:,.0f} "
            f"of {session_info.get('currency', 'INR')} {recommendation['budget']:,.0f} budget — {status} "
            f"· iteration {recommendation['iteration']}",
            s["h2"],
        ))

        for item in recommendation["items"]:
            c = item["catalog_item"]
            header = f"<b>{c['name']}</b> &nbsp;&nbsp; <font color='#6a5bf5'>{item['action'].upper()}</font>"
            story.append(Paragraph(header, s["body"]))
            story.append(Paragraph(
                f"{c['currency']} {c['price']:,.0f} · {c['category'].title()}"
                + (f" · <a href='{c['product_url']}'>view product</a>" if c.get("product_url") else ""),
                s["muted"],
            ))
            story.append(Paragraph(item["rationale"], s["body"]))
            story.append(Spacer(1, 10))

    if floorplan_svg:
        story.append(PageBreak())
        story.append(Paragraph("Floor Plan", s["h2"]))
        try:
            drawing = _svg_drawing(floorplan_svg, max_width=17 * cm)
            story.append(drawing)
        except Exception:  # noqa: BLE001 — a malformed SVG must never break the whole report
            story.append(Paragraph("(Floor plan could not be rendered in this report.)", s["muted"]))

    story.append(Spacer(1, 16))
    story.append(Paragraph(
        "Generated by VisionDecor. Prices and product links were verified at generation time and may change — "
        "see each item's listing for current availability.",
        s["disclosure"],
    ))

    doc.build(story)
    return buf.getvalue()
