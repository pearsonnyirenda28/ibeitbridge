"""
Generates the formal minutes .docx and wraps it in a password-protected,
AES-256 encrypted zip archive.

Why a zip wrapper instead of a "native" password-protected .docx: Word's
own document encryption (MS-OFFCRYPTO's "Agile Encryption") is a
proprietary, fairly involved binary format. python-docx (which generates
the document itself) can't write it, and no well-maintained pure-Python
library implements the write side reliably. Wrapping the plain .docx in
a pyzipper AES-256 encrypted zip is the standard, honest way to deliver a
genuinely encrypted file: real AES-256 (not the weak legacy ZipCrypto
that Python's built-in zipfile module uses), openable with 7-Zip/WinZip/
macOS Archive Utility/Windows' own zip support, at the cost of an extra
"extract with password, then open the .docx" step for the recipient
instead of Word prompting for a password directly on open.

Requires: pip install python-docx pyzipper
"""

import io
from docx import Document as DocxDocument
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH


def build_minutes_docx(meeting) -> bytes:
    """Builds the formal minutes as a .docx and returns its raw bytes."""
    doc = DocxDocument()

    title = doc.add_heading(meeting.title, level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(
        f"{meeting.get_meeting_type_display()} — {meeting.scheduled_date:%Y-%m-%d %H:%M}"
    )
    run.italic = True

    doc.add_paragraph()

    meta_table = doc.add_table(rows=0, cols=2)
    meta_rows = [
        ("Venue", meeting.venue or ("Virtual meeting" if meeting.is_virtual else "—")),
        ("Chairperson", str(meeting.chairperson) if meeting.chairperson else "Not assigned"),
        ("Co-Chair(s) / Vice Chair", ", ".join(str(u) for u in meeting.co_chairs.all()) or "—"),
        ("Minutes recorded by", str(meeting.minute_taker) if meeting.minute_taker else "—"),
        ("Status", meeting.get_status_display()),
    ]
    for label, value in meta_rows:
        row = meta_table.add_row()
        row.cells[0].text = label
        row.cells[0].paragraphs[0].runs[0].bold = True
        row.cells[1].text = value

    doc.add_paragraph()

    present = meeting.attendance_records.filter(present=True).select_related("user")
    if present.exists():
        doc.add_heading("Attendance", level=2)
        for record in present:
            doc.add_paragraph(str(record.user), style="List Bullet")

    agenda_items = meeting.agenda_items.order_by("order")
    if agenda_items.exists():
        doc.add_heading("Agenda", level=2)
        for item in agenda_items:
            p = doc.add_paragraph(style="List Number")
            p.add_run(item.title).bold = True
            if item.presenter:
                p.add_run(f"  (presented by {item.presenter})").italic = True

    resolutions = meeting.resolutions.all()
    if resolutions.exists():
        doc.add_heading("Resolutions", level=2)
        for r in resolutions:
            doc.add_paragraph(f"{r.number}: {r.title} — {r.get_status_display()}", style="List Bullet")

    doc.add_heading("Minutes", level=2)
    for paragraph in (meeting.minutes_text or "No minutes recorded.").split("\n"):
        doc.add_paragraph(paragraph if paragraph.strip() else "")

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def build_encrypted_minutes_zip(meeting, password: str) -> bytes:
    """Wraps the generated .docx in an AES-256 encrypted zip. Returns the
    zip's raw bytes, ready to serve as a download."""
    import pyzipper

    docx_bytes = build_minutes_docx(meeting)
    filename = f"{meeting.title[:50].strip()} - Minutes.docx"

    buffer = io.BytesIO()
    with pyzipper.AESZipFile(
        buffer, "w", compression=pyzipper.ZIP_LZMA, encryption=pyzipper.WZ_AES
    ) as zf:
        zf.setpassword(password.encode("utf-8"))
        zf.writestr(filename, docx_bytes)
    return buffer.getvalue()
