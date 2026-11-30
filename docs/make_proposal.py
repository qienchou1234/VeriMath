# -*- coding: utf-8 -*-
"""把 docs/项目说明.md 转成排版良好的 DOCX（再用 Word 导出 PDF）。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

BASE = Path(__file__).resolve().parent
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "项目说明.md"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else BASE / "VeriMath项目说明.docx"

FONT_CN = "微软雅黑"
FONT_CODE = "Consolas"
DARK = RGBColor(0x1F, 0x38, 0x64)
GRAY = RGBColor(0x59, 0x59, 0x59)

doc = Document()
sec = doc.sections[0]
sec.page_width = Cm(21.0)
sec.page_height = Cm(29.7)
sec.top_margin = Cm(1.9)
sec.bottom_margin = Cm(1.8)
sec.left_margin = Cm(2.1)
sec.right_margin = Cm(2.1)
CONTENT_W = Cm(21.0 - 4.2)

normal = doc.styles["Normal"]
normal.font.name = FONT_CN
normal.font.size = Pt(10.5)
rpr = normal.element.get_or_add_rPr()
rfonts = rpr.find(qn("w:rFonts"))
if rfonts is None:
    rfonts = OxmlElement("w:rFonts")
    rpr.append(rfonts)
for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
    rfonts.set(qn(attr), FONT_CN)


def set_font(run, name=FONT_CN, size=10.5, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN if name == FONT_CN else "宋体")


def add_inline(paragraph, text, size=10.5, color=None):
    tokens = re.split(r"(\*\*.+?\*\*|`.+?`)", text)
    for token in tokens:
        if not token:
            continue
        if token.startswith("**") and token.endswith("**"):
            run = paragraph.add_run(token[2:-2])
            set_font(run, size=size, bold=True, color=color)
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            set_font(run, name=FONT_CODE, size=size - 0.5, color=color)
        else:
            run = paragraph.add_run(token)
            set_font(run, size=size, color=color)


def add_shading(paragraph, color="F2F2F2"):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), color)
    pPr.append(shd)


def add_heading(text, level):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(5)
    run = p.add_run(text)
    if level == 1:
        set_font(run, size=17, bold=True, color=DARK)
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    else:
        set_font(run, size=12.5, bold=True, color=DARK)
        pPr = p._p.get_or_add_pPr()
        pbdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1")
        bottom.set(qn("w:color"), "1F3864")
        pbdr.append(bottom)
        pPr.append(pbdr)


def add_table(rows):
    if not rows:
        return
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, row in enumerate(rows):
        for j, cell_text in enumerate(row):
            cell = table.cell(i, j)
            cell.width = Cm(CONTENT_W.cm / len(row))
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            add_inline(p, cell_text.strip(), size=9)
            if i == 0:
                for run in p.runs:
                    run.bold = True
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


lines = SRC.read_text(encoding="utf-8").splitlines()
i = 0
in_code = False
code_lines: list[str] = []
table_rows: list[list[str]] = []

while i < len(lines):
    line = lines[i].rstrip()

    if line.startswith("```"):
        if in_code:
            for code_line in code_lines:
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.5)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                run = p.add_run(code_line if code_line else " ")
                set_font(run, name=FONT_CODE, size=8.5)
                add_shading(p, "F2F2F2")
            code_lines = []
            in_code = False
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        else:
            in_code = True
        i += 1
        continue

    if in_code:
        code_lines.append(line)
        i += 1
        continue

    if line.startswith("|"):
        if re.match(r"^\|[\s\-:|]+\|$", line.strip()):
            i += 1
            continue
        cells = [c for c in line.strip().strip("|").split("|")]
        table_rows.append(cells)
        # 下一行不是表格则冲刷
        if i + 1 >= len(lines) or not lines[i + 1].startswith("|"):
            add_table(table_rows)
            table_rows = []
        i += 1
        continue

    if not line.strip():
        i += 1
        continue

    if line.startswith("# "):
        add_heading(line[2:].strip(), 1)
    elif line.startswith("## "):
        add_heading(line[3:].strip(), 2)
    elif line.startswith("- "):
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        add_inline(p, line[2:].strip())
    elif re.match(r"^\d+\.\s", line):
        num = re.match(r"^(\d+)\.", line).group(1)
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.8)
        p.paragraph_format.first_line_indent = Cm(-0.4)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(1)
        add_inline(p, f"{num}. " + re.sub(r"^\d+\.\s*", "", line))
    elif line.startswith(">"):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Cm(0.5)
        add_inline(p, line[1:].strip(), color=GRAY)
    else:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.25
        add_inline(p, line.strip())
    i += 1

# 页脚页码
footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = footer.add_run("VeriMath · 周心泉 · 10241510403")
set_font(run, size=8.5, color=GRAY)

doc.core_properties.title = "VeriMath：一个会自我验算的数学解题 Agent"
doc.core_properties.author = "周心泉"
doc.save(OUT)
print("saved:", OUT)
