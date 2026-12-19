import re

from docx import Document
from docx.enum.section import WD_ORIENT  # noqa: F401
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "Times New Roman"


def _set_font(run, size=None, bold=None, italic=None, mono=False):
    name = "Courier New" if mono else FONT
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def _field(paragraph, code):
    run = paragraph.add_run()
    b = OxmlElement("w:fldChar"); b.set(qn("w:fldCharType"), "begin")
    i = OxmlElement("w:instrText"); i.set(qn("xml:space"), "preserve"); i.text = code
    s = OxmlElement("w:fldChar"); s.set(qn("w:fldCharType"), "separate")
    t = OxmlElement("w:t"); t.text = " "
    e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), "end")
    for el in (b, i, s, t, e):
        run._r.append(el)
    return run


def _borders(table, sz=4):
    tbl = table._tbl
    pr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single"); el.set(qn("w:sz"), str(sz)); el.set(qn("w:space"), "0"); el.set(qn("w:color"), "000000")
        borders.append(el)
    pr.append(borders)


def _shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill)
    pr.append(sh)


class Report:
    def __init__(self):
        self.doc = Document()
        sec = self.doc.sections[0]
        sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
        sec.left_margin = sec.right_margin = Cm(2.5)
        sec.top_margin = sec.bottom_margin = Cm(2.3)
        st = self.doc.styles["Normal"]
        st.font.name = FONT
        st.font.size = Pt(12)
        st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.line_spacing = 1.15
        for lvl, size in ((1, 16), (2, 13), (3, 12)):
            hs = self.doc.styles[f"Heading {lvl}"]
            hs.font.name = FONT
            hs.font.size = Pt(size)
            hs.font.bold = True
            hs.font.color.rgb = RGBColor(0, 0, 0)
            hs.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
            hs.element.rPr.rFonts.set(qn("w:ascii"), FONT)
            hs.element.rPr.rFonts.set(qn("w:hAnsi"), FONT)
            for att in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
                hs.element.rPr.rFonts.attrib.pop(qn(att), None)
            hs.paragraph_format.space_before = Pt(14 if lvl == 1 else 10)
            hs.paragraph_format.space_after = Pt(6)
            hs.paragraph_format.keep_with_next = True
        self.tables = {}
        self.figs = {}
        self.chapter = 0
        self._footer()

    def _footer(self):
        p = self.doc.sections[0].footer.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_font(_field(p, "PAGE"), 11)

    def rich(self, p, text, size=None, mono_ok=True):
        for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
            if not part:
                continue
            if part.startswith("**"):
                _set_font(p.add_run(part[2:-2]), size, bold=True)
            elif part.startswith("`") and mono_ok:
                _set_font(p.add_run(part[1:-1]), (size or 12) - 1.5, mono=True)
            else:
                _set_font(p.add_run(part), size)
        return p

    def h1(self, text):
        self.chapter += 1
        self.tcount = 0
        self.fcount = 0
        self.doc.add_heading(f"{self.chapter}. {text}", level=1)

    def h2(self, text):
        self.doc.add_heading(text, level=2)

    def h3(self, text):
        self.doc.add_heading(text, level=3)

    def p(self, text, align="justify", size=None, space_after=None):
        par = self.doc.add_paragraph()
        par.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY, "center": WD_ALIGN_PARAGRAPH.CENTER,
                         "left": WD_ALIGN_PARAGRAPH.LEFT}[align]
        if space_after is not None:
            par.paragraph_format.space_after = Pt(space_after)
        return self.rich(par, text, size)

    def bullets(self, items, numbered=False):
        style = "List Number" if numbered else "List Bullet"
        for it in items:
            par = self.doc.add_paragraph(style=style)
            par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            par.paragraph_format.space_after = Pt(3)
            self.rich(par, it)

    def equation(self, text):
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self.rich(par, text)

    def caption(self, text):
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.space_after = Pt(4)
        par.paragraph_format.keep_with_next = True
        _set_font(par.add_run(text), 10)
        return par

    def table(self, key, caption, header, rows, widths=None, size=10, first_bold=True):
        self.tcount += 1
        label = f"Table {self.chapter}.{self.tcount}"
        self.tables[key] = label
        self.caption(f"{label}: {caption}")
        t = self.doc.add_table(rows=1 + len(rows), cols=len(header))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        _borders(t)
        for j, h in enumerate(header):
            c = t.rows[0].cells[j]
            c.text = ""
            par = c.paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_font(par.add_run(str(h)), size, bold=True)
            _shade(c, "F2F2F2")
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                c = t.rows[i + 1].cells[j]
                c.text = ""
                par = c.paragraphs[0]
                par.alignment = WD_ALIGN_PARAGRAPH.LEFT if (j == 0 or len(str(v)) > 18) else WD_ALIGN_PARAGRAPH.CENTER
                self.rich(par, str(v), size)
                if j == 0 and first_bold:
                    for run in par.runs:
                        run.bold = True
        if widths:
            for row in t.rows:
                for j, w in enumerate(widths):
                    row.cells[j].width = Cm(w)
        for row in t.rows:
            trpr = row._tr.get_or_add_trPr()
            cs = OxmlElement("w:cantSplit"); trpr.append(cs)
        hdr = t.rows[0]._tr.get_or_add_trPr()
        hdr.append(OxmlElement("w:tblHeader"))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)
        return label

    def figure(self, key, path, caption, width=15.5):
        self.fcount += 1
        label = f"Figure {self.chapter}.{self.fcount}"
        self.figs[key] = label
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = True
        par.add_run().add_picture(path, width=Cm(width))
        cap = self.caption(f"{label}: {caption}")
        cap.paragraph_format.keep_with_next = False
        cap.paragraph_format.space_after = Pt(10)
        return label

    def code(self, caption, text):
        self.caption(caption)
        t = self.doc.add_table(rows=1, cols=1)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        _borders(t)
        c = t.rows[0].cells[0]
        c.width = Cm(16)
        c.text = ""
        lines = text.strip("\n").split("\n")
        par = c.paragraphs[0]
        par.paragraph_format.space_after = Pt(0)
        par.paragraph_format.line_spacing = 1.0
        for i, line in enumerate(lines):
            r = par.add_run(line)
            _set_font(r, 9, mono=True)
            if i < len(lines) - 1:
                r.add_break()
        trpr = t.rows[0]._tr.get_or_add_trPr()
        trpr.append(OxmlElement("w:cantSplit"))
        self.doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def toc(self):
        par = self.doc.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_font(par.add_run("Table of Contents"), 16, bold=True)
        _field(self.doc.add_paragraph(), 'TOC \\o "1-2" \\h \\z \\u')

    def page_break(self):
        self.doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def save(self, path):
        self.doc.save(path)
