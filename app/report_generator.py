"""
app/report_generator.py
-----------------------
PDF reports with ReportLab:

* generate_evaluation_pdf    one evaluated answer
* generate_report_card_pdf   one student's exam: marks per question, total,
                             grade, and feedback for every answer
* report_cards_zip           every report card of an exam in one ZIP

All student and model text is XML-escaped before it reaches ReportLab
(whose Paragraph markup would otherwise break on "<" or "&"), and only
characters the built-in fonts can draw are used.
"""

from __future__ import annotations

import io
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PURPLE = colors.HexColor("#7C3AED")
DARK_TEXT = colors.HexColor("#1E1B4B")
SUBTEXT = colors.HexColor("#6B7280")
LIGHT_BG = colors.HexColor("#F5F3FF")
GRID = colors.HexColor("#E5E7EB")
GREEN = colors.HexColor("#059669")
AMBER = colors.HexColor("#B45309")
RED = colors.HexColor("#DC2626")

# Built-in PDF fonts cover Latin-1 only; drop emoji and other symbols.
_UNSUPPORTED = re.compile(r"[^\u0009\u000a\u000d -ÿ–—‘’“”•…]")


def _t(value, limit: Optional[int] = None) -> str:
    """Safe Paragraph text: drop unsupported characters, escape markup, keep line breaks."""
    text = _UNSUPPORTED.sub("", str(value if value is not None else "")).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return escape(text).replace("\n", "<br/>")


def _styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("EGTitle", parent=base["Title"], fontSize=20, textColor=DARK_TEXT, spaceAfter=4),
        "subtitle": ParagraphStyle("EGSub", parent=base["Normal"], fontSize=9, textColor=SUBTEXT, spaceAfter=10),
        "h2": ParagraphStyle("EGH2", parent=base["Heading2"], fontSize=13, textColor=PURPLE, spaceBefore=12, spaceAfter=6),
        "h3": ParagraphStyle("EGH3", parent=base["Heading3"], fontSize=11, textColor=DARK_TEXT, spaceBefore=8, spaceAfter=4),
        "body": ParagraphStyle("EGBody", parent=base["Normal"], fontSize=9.5, textColor=DARK_TEXT, leading=13, spaceAfter=4),
        "small": ParagraphStyle("EGSmall", parent=base["Normal"], fontSize=8, textColor=SUBTEXT, leading=10),
        "label": ParagraphStyle("EGLabel", parent=base["Normal"], fontSize=9, textColor=PURPLE, fontName="Helvetica-Bold"),
    }


def _table(rows, col_widths, header=True) -> Table:
    table = Table(rows, colWidths=col_widths, repeatRows=1 if header else 0)
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.5, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ]
    table.setStyle(TableStyle(style))
    return table


def _bullets(title: str, items: list, styles: dict, color) -> list:
    items = [i for i in (items or []) if str(i).strip()]
    if not items:
        return []
    out = [Paragraph(title, ParagraphStyle("b", parent=styles["body"], textColor=color, fontName="Helvetica-Bold"))]
    out += [Paragraph(f"&bull; {_t(item, 300)}", styles["body"]) for item in items[:6]]
    return out


def _build(elements: list, output_path: Optional[str] = None) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=18 * mm, bottomMargin=18 * mm,
                            leftMargin=18 * mm, rightMargin=18 * mm)
    doc.build(elements)
    pdf = buffer.getvalue()
    if output_path:
        Path(output_path).write_bytes(pdf)
    return pdf


def _generated_on() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


# ─────────────────────────────────────────────
# Single evaluation
# ─────────────────────────────────────────────

def generate_evaluation_pdf(result: dict, output_path: Optional[str] = None) -> bytes:
    """PDF report for one evaluation result (API result or stored evaluation dict)."""
    s = _styles()
    scores = result.get("scores") or {}
    feedback = result.get("feedback") or {}
    elements = [
        Paragraph("ExplainGrade-AI", s["title"]),
        Paragraph(f"Evaluation report &middot; generated {_generated_on()}", s["subtitle"]),
        HRFlowable(width="100%", thickness=2, color=PURPLE, spaceAfter=10),
        Paragraph("Evaluation details", s["h2"]),
        _table([
            [Paragraph("Question", s["label"]), Paragraph(_t(result.get("question"), 1500), s["body"])],
            [Paragraph("Model answer", s["label"]), Paragraph(_t(result.get("model_answer"), 1500), s["body"])],
            [Paragraph("Student answer", s["label"]), Paragraph(_t(result.get("student_answer"), 3000), s["body"])],
        ], [95, 380], header=False),
        Paragraph("Scores", s["h2"]),
        _table([
            ["Metric", "Value"],
            ["Final score", f"{scores.get('final_score', 0) or 0:.1f} / 10"],
            ["Grade", str(scores.get("grade", "-"))],
            ["LLM score", f"{scores.get('llm_score', 0) or 0:.1f} / 10"],
            ["Similarity score", f"{scores.get('similarity_score', 0) or 0:.1f} / 10"],
            ["Confidence", f"{(scores.get('confidence_score') or 0) * 100:.0f}%"],
            ["Grading method", _t(scores.get("evaluation_method", "-"))],
        ], [200, 275]),
    ]

    criteria = scores.get("criteria_scores") or []
    if criteria:
        elements.append(Paragraph("Rubric criteria", s["h2"]))
        rows = [["Criterion", "Score", "Evidence / reason"]]
        for c in criteria:
            detail = _t(c.get("reason"), 300)
            if c.get("evidence"):
                detail = f"<i>&ldquo;{_t(c['evidence'], 200)}&rdquo;</i><br/>{detail}"
            rows.append([Paragraph(_t(c.get("criterion"), 120), s["body"]),
                         f"{float(c.get('score', 0)):.1f}/10", Paragraph(detail, s["body"])])
        elements.append(_table(rows, [150, 55, 270]))

    elements.append(Paragraph("Feedback", s["h2"]))
    elements.append(Paragraph(_t(feedback.get("summary") or "No feedback available.", 2000), s["body"]))
    elements += _bullets("Strengths", feedback.get("strengths"), s, GREEN)
    elements += _bullets("Missing concepts", feedback.get("missing_concepts"), s, AMBER)
    elements += _bullets("How to improve", feedback.get("improvement_tips"), s, PURPLE)
    elements += [
        Spacer(1, 14),
        HRFlowable(width="100%", thickness=0.5, color=GRID),
        Paragraph("Generated by ExplainGrade-AI. AI-assisted grades should be checked by a teacher.", s["small"]),
    ]
    return _build(elements, output_path)


# ─────────────────────────────────────────────
# Exam report card
# ─────────────────────────────────────────────

def generate_report_card_pdf(detail: dict, output_path: Optional[str] = None) -> bytes:
    """Report card for one exam submission (app.exams.submission_detail output)."""
    s = _styles()
    student = detail.get("student") or {}
    exam = detail.get("exam") or {}
    roll = f" &middot; Roll no. {_t(student.get('roll_number'))}" if student.get("roll_number") else ""

    elements = [
        Paragraph(_t(exam.get("title") or "Exam report card"), s["title"]),
        Paragraph(
            f"{_t(exam.get('subject') or '')}{' &middot; ' if exam.get('subject') else ''}"
            f"Report card for <b>{_t(student.get('name'))}</b>{roll} &middot; generated {_generated_on()}",
            s["subtitle"],
        ),
        HRFlowable(width="100%", thickness=2, color=PURPLE, spaceAfter=10),
    ]

    pct = float(detail.get("percentage") or 0)
    result_color = GREEN if pct >= 60 else AMBER if pct >= 40 else RED
    summary = _table([
        ["Total", "Percentage", "Grade", "Answers reviewed by teacher"],
        [f"{detail.get('total_marks', 0):g} / {detail.get('max_total', 0):g}", f"{pct:.1f}%",
         str(detail.get("grade", "-")),
         f"{sum(1 for a in detail.get('answers', []) if a.get('reviewed'))} of "
         f"{sum(1 for a in detail.get('answers', []) if a.get('status') == 'graded')}"],
    ], [120, 110, 80, 165])
    summary.setStyle(TableStyle([("TEXTCOLOR", (1, 1), (2, 1), result_color),
                                 ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                                 ("FONTSIZE", (0, 1), (-1, 1), 11)]))
    elements.append(summary)

    elements.append(Paragraph("Marks by question", s["h2"]))
    rows = [["Question", "Marks", "Status"]]
    for a in detail.get("answers", []):
        if a.get("status") == "unanswered":
            status = "Not answered"
        elif a.get("reviewed"):
            status = "Checked by teacher"
        elif a.get("needs_review"):
            status = "Awaiting teacher review"
        else:
            status = "AI graded"
        rows.append([Paragraph(f"<b>{_t(a.get('label'))}</b> {_t(a.get('question'), 140)}", s["body"]),
                     f"{a.get('marks', 0):g} / {a.get('max_marks', 0):g}", status])
    elements.append(_table(rows, [300, 70, 105]))

    for a in detail.get("answers", []):
        block = [Paragraph(f"{_t(a.get('label'))} &middot; {a.get('marks', 0):g} / {a.get('max_marks', 0):g} marks", s["h3"])]
        if a.get("status") == "unanswered":
            block.append(Paragraph("No answer was found for this question.", s["body"]))
            elements.append(KeepTogether(block))
            continue
        if a.get("teacher_feedback"):
            block.append(Paragraph(f"<b>Teacher's comment:</b> {_t(a['teacher_feedback'], 800)}", s["body"]))
        if a.get("summary"):
            block.append(Paragraph(_t(a["summary"], 1200), s["body"]))
        block += _bullets("Strengths", a.get("strengths"), s, GREEN)
        block += _bullets("Missing concepts", a.get("missing_concepts"), s, AMBER)
        block += _bullets("How to improve", (a.get("improvement_tips") or [])[:3], s, PURPLE)
        elements.append(KeepTogether(block))

    if detail.get("unmatched"):
        labels = ", ".join(_t(u.get("label")) for u in detail["unmatched"])
        elements.append(Paragraph(f"Answers labelled {labels} did not match any question on this exam.", s["small"]))
    elements += [
        Spacer(1, 14),
        HRFlowable(width="100%", thickness=0.5, color=GRID),
        Paragraph("Generated by ExplainGrade-AI. Marks marked 'AI graded' have not yet been checked by a teacher.", s["small"]),
    ]
    return _build(elements, output_path)


def report_card_filename(detail: dict) -> str:
    student = detail.get("student") or {}
    base = f"{student.get('roll_number') or ''}_{student.get('name') or 'student'}".strip("_")
    return re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_") + ".pdf"


def report_cards_zip(details: list) -> bytes:
    """ZIP containing one report card PDF per submission."""
    buffer = io.BytesIO()
    used = set()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for detail in details:
            name = report_card_filename(detail)
            stem, n = name[:-4], 2
            while name in used:
                name, n = f"{stem}_{n}.pdf", n + 1
            used.add(name)
            archive.writestr(name, generate_report_card_pdf(detail))
    return buffer.getvalue()
