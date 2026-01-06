import json
import io
from datetime import datetime
from typing import Dict, Any, List

# exports live here so app.py stays readable-ish
# (also easier to swap out pdf styling later if we ever care)

def export_json_bytes(report: Dict[str, Any]) -> bytes:
    # straight dump, mostly for audit log / debugging / "download artifact"
    # ensure_ascii=False so unicode doesn’t get turned into \u1234 junk
    return json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8")


def export_pdf_bytes(report: Dict[str, Any]) -> bytes:
    """
    Creates a simple, clean PDF report. (Hackathon judges love exports.)
    """
    # reportlab is kinda old but it just works for basic PDFs
    # kept minimal on purpose — trying to do fancy layout here is a rabbit hole
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()  # memory buffer -> no temp files lying around
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter  # width unused but i like having it there

    # cursor-ish variable for vertical position
    # (pdf is basically manual drawing, welcome to 1999)
    y = height - 60

    # header
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "VisionPath — Intelligence & Compliance Report")
    y -= 22

    # timestamp
    c.setFont("Helvetica", 10)
    c.drawString(50, y, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    y -= 18

    # ------------------------
    # Summary block
    # ------------------------
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Summary")
    y -= 14

    c.setFont("Helvetica", 10)
    for line in _wrap(report.get("summary", ""), 95):
        c.drawString(50, y, line)
        y -= 12

        # page break guard (this threshold is basically vibes + testing)
        if y < 70:
            c.showPage()
            y = height - 60

    # ------------------------
    # Hazards section
    # ------------------------
    hazards = report.get("hazards", []) or []

    y -= 6
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, f"Hazards ({len(hazards)})")
    y -= 14

    c.setFont("Helvetica", 10)
    for h in hazards:
        title = h.get("title", "Hazard")
        sev = h.get("severity", "?")

        # hazard title line
        c.setFont("Helvetica-Bold", 10)
        c.drawString(50, y, f"- {title} (Severity {sev}/10)")
        y -= 12

        # immediate action (indented a bit)
        c.setFont("Helvetica", 10)
        for line in _wrap(h.get("immediate_action", ""), 95):
            c.drawString(65, y, line)
            y -= 12

        # manual reference if we have one
        ref = h.get("manual_reference", "") or ""
        if ref.strip():
            for line in _wrap(f"Manual: {ref}", 95):
                c.drawString(65, y, line)
                y -= 12

        # little spacer between hazards so it doesn’t look like a wall of text
        y -= 6

        if y < 70:
            c.showPage()
            y = height - 60

    # ------------------------
    # Compliance section
    # ------------------------
    compliance = report.get("compliance", []) or []

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, f"Compliance Checks ({len(compliance)})")
    y -= 14

    c.setFont("Helvetica", 10)
    for r in compliance[:18]:  # cap so the pdf doesn’t become a novel
        line = f"- {r.get('rule','Rule')} — {r.get('status','unknown').upper()}: {r.get('reason','')}"
        for l in _wrap(line, 95):
            c.drawString(50, y, l)
            y -= 12
            if y < 70:
                c.showPage()
                y = height - 60

    # ------------------------
    # Checklist section
    # ------------------------
    checklist = report.get("recommended_checklist", []) or []

    y -= 6
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Recommended Checklist")
    y -= 14

    c.setFont("Helvetica", 10)
    for item in checklist:
        # using a bullet char here is fine in Helvetica (usually)
        # if it ever breaks on some systems we can swap to '-' easily
        for l in _wrap(f"• {item}", 95):
            c.drawString(50, y, l)
            y -= 12
            if y < 70:
                c.showPage()
                y = height - 60

    # done
    c.showPage()
    c.save()
    buf.seek(0)
    return buf.read()


def _wrap(text: str, width: int) -> List[str]:
    # ultra-basic word wrap
    # reportlab doesn't wrap automatically, so yeah… we roll our own
    words = (text or "").split()
    lines, cur = [], []
    n = 0

    for w in words:
        # if adding this word would go over, flush the line
        if n + len(w) + (1 if cur else 0) > width:
            lines.append(" ".join(cur))
            cur = [w]
            n = len(w)
        else:
            cur.append(w)
            # spacing math is always annoying, this is "good enough"
            n += len(w) + (1 if cur else 0)

    if cur:
        lines.append(" ".join(cur))

    return lines
