"""Xuất thuyết minh Word (.docx): bằng python-docx nếu có, nếu không thì bằng ``ooxml`` (thư viện chuẩn)."""
from __future__ import annotations

from .content import build

try:
    from docx import Document
    from docx.shared import Cm, Pt
except ImportError:  # trang web Pyodide, máy không cài python-docx
    Document = None


def write_docx(res, path) -> None:
    if Document is None:
        from .ooxml import write_docx as _w
        _w(path, build(res))
        return
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = Cm(2.5)
    sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2)
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    for b in build(res):
        k = b[0]
        if k == "title":
            doc.add_heading(b[1], level=0)
        elif k == "h1":
            doc.add_heading(b[1], level=1)
        elif k == "h2":
            doc.add_heading(b[1], level=2)
        elif k == "p":
            doc.add_paragraph(b[1])
        elif k == "li":
            doc.add_paragraph(b[1], style="List Bullet")
        elif k == "table":
            head, rows = b[1], b[2]
            t = doc.add_table(rows=1, cols=len(head))
            t.style = "Table Grid"
            for i, h in enumerate(head):
                t.rows[0].cells[i].text = str(h)
                for p in t.rows[0].cells[i].paragraphs:
                    for r in p.runs:
                        r.bold = True
            for row in rows:
                cells = t.add_row().cells
                for i, c in enumerate(row):
                    cells[i].text = str(c)
            fs = Pt(9) if len(head) > 5 else Pt(11)
            for row in t.rows:
                for c in row.cells:
                    for p in c.paragraphs:
                        for r in p.runs:
                            r.font.size = fs
            doc.add_paragraph()
    doc.save(path)
