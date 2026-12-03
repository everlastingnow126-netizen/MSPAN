# -*- coding: utf-8 -*-
"""论文用 Materials and Methods —— 单一段落、面向生物学读者。

设计目标: 期刊 M&M 的"一段式"写法(常见于工具/方法类论文),
全文一个自然段(公式以居中展示行穿插,属排版惯例不计为分段),
全部技术概念均以生物学者熟悉的语言即时解释, 不预设编程/机器学习背景。
六条公式保留并各配一句人话解读。

运行: .venv/Scripts/python MSPAN/make_methods_paper.py
输出: MSPAN/Methods_MSPAN_paper.docx / .md
"""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.shared import Pt

OUT = Path(__file__).resolve().parent

# flows = 一个连续段落; "FORMULA::" 条目渲染为居中斜体展示行(原位穿插)
FLOWS = [
    "MSPAN (Multi-omics Spatial Prediction framework for Amino acid "
    "and polyamine Networks) addresses a practical question in "
    "translational metabolomics: when the literature reports that a "
    "metabolite is altered in a disease, where in the brain is that "
    "metabolite normally found? The framework draws on four public "
    "mouse-brain resources — pixel-level MALDI mass-spectrometry "
    "imaging of 110 metabolites in two wild-type, one "
    "Alzheimer's-disease (5xFAD) and one Pompe-disease (Gaa−/−) mice "
    "(MetaVision3D, Zenodo 14212427, CC BY 4.0); a quantitative atlas "
    "of 853 metabolites in ten dissected regions across four ages and "
    "both sexes (Ding J. et al., Nat Commun 2021); region-resolved "
    "abundances of 1,518 metabolite entries under three physiological "
    "states (MBSMA, Neurosci Bull 2026); and 76,767 annotations from "
    "142 publicly deposited mouse-brain imaging datasets (METASPACE, "
    "Nat Methods 2021) — all mapped onto the Allen Mouse Brain Common "
    "Coordinate Framework, the community-standard anatomical map of "
    "the mouse brain.",

    "Literature evidence was collected automatically: for each queried "
    "substance, PubMed was searched through the NCBI web service for "
    "studies comparing the specified disease with healthy controls in "
    "the specified tissue, using the substance's curated synonyms and "
    "requiring control-group keywords; human studies were included and "
    "reviews excluded by default. Studies whose title or abstract "
    "additionally used direction words (increased, decreased, "
    "elevated, reduced, altered and the like) were counted as "
    "'differential evidence', and the direction of change was tallied "
    "from up to sixty abstracts per substance, giving each metabolite "
    "a literature trend (predominantly up, predominantly down, or "
    "mixed) together with example PubMed identifiers (PMIDs) for "
    "manual verification. This literature vote is a screening aid for "
    "hypothesis generation rather than a formal meta-analysis.",

    "Because the same metabolite carries different names across "
    "databases (for example, GABA also appears as "
    "'gamma-Aminobutyric Acid (GABA)'), every substance was matched "
    "to each resource by exact, prefix or abbreviation correspondence "
    "after removing punctuation and letter case — deliberately "
    "avoiding loose substring matching, which would falsely pair "
    "short-chain acids with their larger derivatives. For matched "
    "substances, imaging intensities were first aligned to the "
    "standard brain map by automated registration (so that brains "
    "with individual differences in shape can be compared region by "
    "region), and each brain region received a value equal to the "
    "average signal over its pixels; atlas concentrations and database "
    "abundances were averaged over ages, sexes and anaesthesia states "
    "as appropriate. Because the three resources use different units, "
    "each substance's regional profile was scaled to its richest "
    "region (set to 1), so analyses compare where a metabolite "
    "concentrates rather than how much of it exists in absolute "
    "terms.",

    "To ask whether these spatial patterns themselves predict the "
    "literature findings, MSPAN includes an optional self-supervised "
    "analysis adapted from the DTIAM framework (Lu Z. et al., Nat "
    "Commun 16:2548, 2025). In brief, the computer is taught by "
    "fill-in-the-blank exercises: 15% of each substance's regional "
    "values are hidden and a small artificial neural network must "
    "reconstruct them while simultaneously learning three related "
    "tasks — placing the hidden value into one of five "
    "concentration bins (rewarded for assigning high probability to "
    "the correct bin, the standard cross-entropy penalty),",

    "FORMULA::L_tok = -(1/N) SUM_{i in mask} SUM_{j=1..V} y_ij log p_ij      (2)",

    "recovering the hidden numeric value itself (mean-squared error, "
    "which penalizes large mistakes progressively more),",

    "FORMULA::L_val = (1/N) SUM_{i in mask} (y_i - y_hat_i)^2      (3)",

    "and remembering which of the reference databases contain the "
    "substance (a yes/no task per database, binary cross-entropy):",

    "FORMULA::L_mem = -(1/M) SUM_{k=1..M} [y_k log p_k + (1-y_k) log(1-p_k)]      (4)",

    "The three penalties are simply summed during training,",

    "FORMULA::L_pre = L_tok + L_val + L_mem      (5)",

    "and the network's internal representation of each substance — its "
    "'spatial signature' — is then used to predict how many "
    "differential studies the substance accumulated and whether the "
    "literature points up or down. Similarity between brain regions, "
    "in turn, was quantified with a self-attention score, a weighted "
    "similarity measure in which regions with alike substance patterns "
    "attend strongly to one another,",

    "FORMULA::Attention(Q, K, V) = softmax(Q K^T / sqrt(d)) V      (1)",

    "and the two predictions were made by a two-step ensemble in which "
    "first-round estimates are averaged and recombined with the "
    "spatial signatures in a second round,",

    "FORMULA::y_hat = g([z; OOF_1(z); OOF_2(z)])      (6)",

    "Crucially, every reported accuracy figure derives from "
    "out-of-fold predictions — substances never used while fitting "
    "the corresponding model, the computational analogue of scoring "
    "an exam with unseen questions (Spearman correlation for counts; "
    "AUROC, where 1.0 is perfect and 0.5 is chance, for direction); "
    "a fixed random seed (42) guarantees reproducibility, and at "
    "typical sample sizes these scores are descriptive rather than "
    "definitive.",

    "Each analysis returns per-substance rankings of brain regions, "
    "hotspot regions shared by many differential substances, a "
    "substance-by-region overview matrix, database-matching coverage, "
    "publication-style brain maps for every substance (sagittal and "
    "coronal), and a complete Excel workbook; MSPAN runs entirely on "
    "the user's computer (Python 3.11; source code and a detailed "
    "technical record are provided at the project repository) and "
    "requires internet access only for the PubMed queries.",
]


def build():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(11)

    def center(text, size, bold=False, italic=False):
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold, r.italic = bold, italic
        r.font.size = Pt(size)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    center("Materials and Methods", 15, bold=True)
    center("MSPAN: a Multi-omics Spatial Prediction framework for Amino "
           "acid and polyamine Networks", 11, italic=True)

    buf = []
    for item in FLOWS:
        if item.startswith("FORMULA::"):
            if buf:
                p = doc.add_paragraph(" ".join(buf))
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                pf = p.paragraph_format
                pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
                pf.line_spacing = 1.3
                pf.space_after = Pt(6)
                buf = []
            fp = doc.add_paragraph()
            fr = fp.add_run(item[len("FORMULA::"):])
            fr.italic = True
            fr.font.name = "Times New Roman"
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            fp.paragraph_format.space_before = Pt(4)
            fp.paragraph_format.space_after = Pt(6)
        else:
            buf.append(item)
    if buf:
        p = doc.add_paragraph(" ".join(buf))
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
        pf.line_spacing = 1.3

    try:
        doc.save(OUT / "Methods_MSPAN_paper.docx")
    except PermissionError:
        doc.save(OUT / "Methods_MSPAN_paper_new.docx")

    md = ["# Materials and Methods",
          "", "*MSPAN: a Multi-omics Spatial Prediction framework for "
          "Amino acid and polyamine Networks*", ""]
    for item in FLOWS:
        if item.startswith("FORMULA::"):
            md.append(f"*{item[len('FORMULA::'):]}*")
        else:
            md.append(item)
        md.append("")
    (OUT / "Methods_MSPAN_paper.md").write_text("\n".join(md),
                                                encoding="utf-8")
    print("OK: Methods_MSPAN_paper.docx / .md")


if __name__ == "__main__":
    build()
