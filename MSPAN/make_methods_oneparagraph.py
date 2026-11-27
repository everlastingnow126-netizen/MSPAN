# -*- coding: utf-8 -*-
"""把 Methods_MSPAN_unified.docx 合并为一个正文段落, 严格保留公式展示格式。

正文(8 节 prose)按原顺序拼接为一个自然段; 6 条公式保持原有的
居中 + 斜体 + Times New Roman 展示行格式, 在原位置穿插(论文排版惯例);
参考文献保留编号列表。直接读取 unified.docx, 用户在 Word 里改过原文后
重跑本脚本即可同步。

运行: .venv/Scripts/python MSPAN/make_methods_oneparagraph.py
输出: MSPAN/Methods_MSPAN_oneparagraph.docx / .md
"""
import re
from pathlib import Path

import docx
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.shared import Pt

HERE = Path(__file__).resolve().parent
SRC = HERE / "Methods_MSPAN_unified.docx"


def classify(par):
    """(kind, text): kind in title/sub/h/prose/formula/refhead/ref."""
    t = par.text.strip()
    if not t:
        return "blank", ""
    align = str(par.alignment)
    bold = bool(par.runs and par.runs[0].bold)
    italic = bool(par.runs and par.runs[0].italic)
    if "CENTER" in align and bold:
        return "title", t
    if "CENTER" in align and italic:
        # 公式行严格以编号 (1)-(6) 结尾; 居中斜体的副标题不是公式
        if re.search(r"\(\d\)$", t):
            return "formula", t
        return "sub", t
    if bold and t[0].isdigit() and t[1:3] == ". ":
        return "refhead" if t.lower().startswith("9.") else "h", t
    return "prose", t


def main():
    src = docx.Document(str(SRC))
    flows = []            # ("prose", text) / ("formula", text)
    refs = []
    mode = "body"
    for par in src.paragraphs:
        kind, text = classify(par)
        if kind == "title":
            continue
        if kind == "h":
            if text.lower().startswith("9."):
                mode = "refs"
            continue                      # 小节标题不进入正文段
        if kind == "refhead":
            mode = "refs"
            continue
        if kind == "formula":
            flows.append(("formula", text))
        elif kind == "prose":
            if mode == "refs":
                refs.append(text)
            else:
                flows.append(("prose", text))

    # ---------------- docx ----------------
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    def add_title(text, size, bold=False, italic=False):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        r.font.size = Pt(size)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        return p

    add_title("Materials and Methods", 15, bold=True)
    add_title("MSPAN: a Multi-omics Spatial Prediction framework for "
              "Amino acid and polyamine Networks", 11, italic=True)

    # 单一正文段: prose 拼接; 公式在原位作为独立展示行
    buf = []
    for kind, text in flows:
        if kind == "prose":
            buf.append(text)
        else:
            if buf:
                p = doc.add_paragraph(" ".join(buf))
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                pf = p.paragraph_format
                pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
                pf.line_spacing = 1.3
                buf = []
            fp = doc.add_paragraph()
            fr = fp.add_run(text)          # 与 unified 完全相同的公式样式
            fr.italic = True
            fr.font.name = "Times New Roman"
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fp.paragraph_format.space_before = Pt(4)
            fp.paragraph_format.space_after = Pt(6)
    if buf:
        p = doc.add_paragraph(" ".join(buf))
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        pf.line_spacing = 1.3

    # 参考文献(保留编号列表)
    rh = doc.add_paragraph()
    rr = rh.add_run("References")
    rr.bold = True
    rr.font.size = Pt(12)
    for ref in refs:
        rp = doc.add_paragraph(ref)
        rp.paragraph_format.line_spacing = 1.3
        rp.paragraph_format.space_after = Pt(4)

    out = HERE / "Methods_MSPAN_oneparagraph.docx"
    try:
        doc.save(out)
    except PermissionError:
        out = HERE / "Methods_MSPAN_oneparagraph_new.docx"
        doc.save(out)

    # ---------------- md ----------------
    md = ["# Materials and Methods (single paragraph)",
          "", "*MSPAN: a Multi-omics Spatial Prediction framework for "
          "Amino acid and polyamine Networks*", ""]
    for kind, text in flows:
        md.append(f"*{text}*" if kind == "formula" else text)
        if kind == "formula":
            md.append("")
    md += ["", "## References", ""] + refs + [""]
    (HERE / "Methods_MSPAN_oneparagraph.md").write_text(
        "\n".join(md), encoding="utf-8")
    print("OK:", out.name, "| prose blocks:",
          sum(1 for k, _ in flows if k == "prose"),
          "| formulas:", sum(1 for k, _ in flows if k == "formula"),
          "| refs:", len(refs))


if __name__ == "__main__":
    main()
