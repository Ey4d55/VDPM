"""Word styling for the manuscript build (used by ``paper/build.py``).

* :func:`make_reference` writes ``paper/reference.docx`` from pandoc's default reference
  document: A4 pages with 2.5 cm margins, 11 pt serif body text, numbered-style headings and
  smaller captions.
* :func:`finish` post-processes a built document: three-rule tables (top, below the header,
  bottom) in 9 pt, and figures kept with their captions.

Requires ``python-docx``; the build falls back to pandoc's defaults without it.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BODY_FONT = "Times New Roman"


def _style(doc: Any, name: str) -> Any:
    """Style by display name or id (python-docx lower-cases some built-in names)."""
    for st in doc.styles:
        if st.name.lower() == name.lower() or st.style_id == name.replace(" ", ""):
            return st
    return None


def _font(style: Any) -> None:
    """Set the body font explicitly, removing the theme-font references of the style."""
    style.font.name = BODY_FONT
    rfonts = style.element.rPr.rFonts
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rfonts.get(qn(attr)) is not None:
            del rfonts.attrib[qn(attr)]
    rfonts.set(qn("w:eastAsia"), BODY_FONT)


def make_reference(path: Path) -> None:
    subprocess.run(
        ["pandoc", "-o", str(path), "--print-default-data-file", "reference.docx"], check=True
    )
    doc = Document(str(path))
    for sec in doc.sections:
        sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, side, Cm(2.5))
    for name in ("Normal", "Body Text", "First Paragraph", "Compact", "Block Text"):
        s = _style(doc, name)
        if s is not None:
            _font(s)
            s.font.size = Pt(11)
            pf = s.paragraph_format
            pf.line_spacing = 1.15
            if name in ("Body Text", "First Paragraph"):
                pf.space_after = Pt(6)
                pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for name, size in (
        ("Title", 16),
        ("Subtitle", 13),
        ("Heading 1", 13),
        ("Heading 2", 12),
        ("Heading 3", 11),
    ):
        s = _style(doc, name)
        if s is not None:
            _font(s)
            s.font.size = Pt(size)
            s.font.bold = True
            s.font.italic = name == "Heading 3"
            s.font.color.rgb = RGBColor(0, 0, 0)
            s.paragraph_format.space_before = Pt(12 if name.startswith("Heading") else 0)
            s.paragraph_format.space_after = Pt(6)
            s.paragraph_format.keep_with_next = True
    for name in ("Caption", "Image Caption", "Table Caption"):
        s = _style(doc, name)
        if s is not None:
            _font(s)
            s.font.size = Pt(9.5)
            s.font.italic = False
            s.paragraph_format.space_after = Pt(10)
            s.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    bib = _style(doc, "Bibliography")
    if bib is not None:
        bib.font.size = Pt(10)
    doc.save(str(path))


def _border(tag: str, size: int) -> OxmlElement:
    el = OxmlElement(f"w:{tag}")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(size))
    el.set(qn("w:space"), "0")
    el.set(qn("w:color"), "000000")
    return el


def finish(path: Path) -> None:
    doc = Document(str(path))
    for table in doc.tables:
        tbl_pr = table._tbl.tblPr
        for old in tbl_pr.findall(qn("w:tblBorders")):
            tbl_pr.remove(old)
        borders = OxmlElement("w:tblBorders")
        borders.append(_border("top", 8))
        borders.append(_border("bottom", 8))
        tbl_pr.append(borders)
        for i, row in enumerate(table.rows):
            for cell in row.cells:
                if i == 0:
                    tc_pr = cell._tc.get_or_add_tcPr()
                    tcb = OxmlElement("w:tcBorders")
                    tcb.append(_border("bottom", 4))
                    tc_pr.append(tcb)
                for par in cell.paragraphs:
                    par.paragraph_format.space_after = Pt(0)
                    par.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for run in par.runs:
                        run.font.size = Pt(9)
                        if i == 0:
                            run.font.bold = True
    # table captions ("Table N. ...") as captions, kept with their table
    for par in doc.paragraphs:
        tcap = _style(doc, "Table Caption")
        if re.match(r"Table \d+\. ", par.text) and tcap is not None:
            par.style = tcap
            par.paragraph_format.keep_with_next = True
    # keep each figure on the page of its caption
    for par in doc.paragraphs:
        if par._p.xpath(".//w:drawing") and par.style.name.lower() in (
            "captioned figure",
            "figure",
        ):
            par.paragraph_format.keep_with_next = True
    doc.save(str(path))
