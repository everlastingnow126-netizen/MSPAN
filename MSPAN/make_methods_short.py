# -*- coding: utf-8 -*-
"""生成浓缩为一段的 Methods(重点保留 ML 模块细节, 其余极简)。

运行: .venv/Scripts/python MSPAN/make_methods_short.py
输出: MSPAN/Methods_MSPAN_short.docx / .md
"""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml.ns import qn
from docx.shared import Pt

OUT = Path(__file__).resolve().parent

PARA = (
    "MSPAN examines whether disease-associated metabolic alterations "
    "reported in the literature are mirrored in the spatial organization "
    "of the mouse brain. Literature evidence was mined from PubMed "
    "through NCBI E-utilities: for each substance, queries combined a "
    "disease block (MeSH-expanded), a tissue block and curated synonym "
    "blocks with a control-group filter, and the direction of change was "
    "voted from the sixty highest-ranked abstracts, so all counts "
    "represent bibliometric screening rather than formal meta-analysis "
    "and example PMIDs are retained for verification. Substance names "
    "were harmonized across four resources - the MetaVision3D MALDI-MSI "
    "atlas (four samples, 110 substances), an ageing-brain metabolome "
    "atlas (853 metabolites across 10 regions), MBSMA (1,518 entries "
    "across 11 regions) and METASPACE (142 public datasets, 76,767 "
    "annotations) - using normalized exact, prefix and "
    "parenthetical-abbreviation matching, while free-text matching was "
    "deliberately avoided to prevent derivative false positives. "
    "Regional values were computed as voxel-weighted means after affine "
    "registration to the Allen Mouse Brain Common Coordinate Framework, "
    "or as replicate-weighted concentrations, and each substance profile "
    "was min-max normalized to its maximal region. The analytical core "
    "of MSPAN is a self-supervised multi-task learning module adapted "
    "from the DTIAM paradigm (Lu Z. et al., Nature Communications "
    "16:2548, 2025). Each regional profile was corrupted by masking 15% "
    "of its entries, and a multilayer perceptron (hidden sizes 32-16) "
    "was optimized jointly against three auxiliary losses: a "
    "masked-token cross-entropy over five quantile value bins (Eq. 2), "
    "a masked-value mean-squared error (Eq. 3) and a database-membership "
    "binary cross-entropy (Eq. 4), with the total pre-training objective "
    "L_pre = L_tok + L_val + L_mem (Eq. 5); region-level co-activation "
    "was summarized by scaled dot-product self-attention, "
    "Attention(Q, K, V) = softmax(QK^T/sqrt(d))V (Eq. 1); and downstream "
    "prediction of differential-study counts (regression) and of the "
    "literature direction of change (classification) used a two-layer "
    "stacking ensemble with five-times five-fold bagged out-of-fold "
    "averaging, y_hat = g([z; OOF(z)]) (Eq. 6), evaluated exclusively by "
    "out-of-fold Spearman correlation and AUROC/AUPR. Missing entries "
    "were imputed with per-region medians and the random seed was fixed "
    "(42). The framework runs entirely locally as a desktop application, "
    "a portable edition or a command-line tool and requires no data "
    "upload; extended methodological details, per-database provenance "
    "and complete references are provided in the full Methods."
)


def build():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)
    h = doc.add_paragraph()
    r = h.add_run("Materials and Methods (condensed)")
    r.bold = True
    r.font.size = Pt(14)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph()
    rs = sub.add_run("MSPAN: a Multi-omics Spatial Prediction framework "
                     "for Amino acid and polyamine Networks")
    rs.italic = True
    rs.font.size = Pt(11)
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph(PARA)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = 1.3
    try:
        doc.save(OUT / "Methods_MSPAN_short.docx")
    except PermissionError:
        doc.save(OUT / "Methods_MSPAN_short_new.docx")
    (OUT / "Methods_MSPAN_short.md").write_text(
        "# Materials and Methods (condensed)\n\n" + PARA + "\n",
        encoding="utf-8")
    print("OK: Methods_MSPAN_short.docx / .md")


if __name__ == "__main__":
    build()
