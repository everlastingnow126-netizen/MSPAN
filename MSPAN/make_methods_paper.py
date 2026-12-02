# -*- coding: utf-8 -*-
"""论文用 Materials and Methods —— 面向生物学读者的简洁版。

设计目标: 期刊 M&M 的常规篇幅与口吻, 每个技术动作都有生物学动机,
六条公式保留展示格式且各配一句"人话"解读; 非算法背景读者可顺读全文。

运行: .venv/Scripts/python MSPAN/make_methods_paper.py
输出: MSPAN/Methods_MSPAN_paper.docx / .md
"""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.shared import Pt

OUT = Path(__file__).resolve().parent

# 每节 = (小节标题, [段落...]); 段落以 FORMULA:: 开头 = 居中斜体展示公式
SECTIONS = [
    ("Overview",
     ["MSPAN (Multi-omics Spatial Prediction framework for Amino acid "
      "and polyamine Networks) connects disease-associated metabolic "
      "changes reported in the biomedical literature with the spatial "
      "organization of the mouse brain. A query specifies a disease, a "
      "tissue or biofluid, and either a substance category or a custom "
      "substance list. The framework (i) searches PubMed automatically for "
      "controlled disease-versus-healthy studies reporting alterations of "
      "each substance, (ii) matches every substance to four independent "
      "mouse-brain metabolomic resources, (iii) converts the matched "
      "evidence into anatomically resolved values on the Allen Mouse Brain "
      "Common Coordinate Framework (CCF), and (iv) summarizes and "
      "visualizes the results, including an optional machine-learning "
      "analysis adapted from DTIAM. MSPAN runs entirely on the user's "
      "computer and is provided as a desktop application, a web interface "
      "and a command-line tool."]),

    ("Data sources",
     ["Four public resources were integrated. (1) MetaVision3D provides "
      "pixel-level matrix-assisted laser desorption/ionization "
      "mass-spectrometry imaging (MALDI-MSI) of 110 metabolites and "
      "lipids in sagittal half-brain sections of four mice — two "
      "wild-type, a 5xFAD Alzheimer's disease model and a Gaa−/− Pompe "
      "disease model (negative-ion mode; Zenodo 14212427, CC BY 4.0). "
      "(2) An ageing-brain metabolome atlas reports absolute "
      "concentrations (ng per g fresh weight) of 853 metabolites in ten "
      "dissected brain regions of mice aged 3, 16, 59 and 92 weeks, in "
      "both sexes. (3) MBSMA provides region-resolved abundances of "
      "1,518 metabolite entries across eleven dissected regions under "
      "awake, inhalation-anaesthetized and intraperitoneally "
      "anaesthetized conditions. (4) METASPACE aggregates 76,767 "
      "molecular annotations from 142 publicly deposited mouse-brain "
      "MALDI-MSI datasets and was used to report detection evidence "
      "only. Brain-region annotations were taken from the Allen Mouse "
      "Brain CCF; fine structures were grouped into the major divisions "
      "(isocortex, hippocampal formation, olfactory areas, cerebral "
      "nuclei, thalamus, hypothalamus, midbrain, pons, medulla, "
      "cerebellum, and white-matter and ventricular divisions)."]),

    ("Literature evidence",
     ["For each substance, PubMed was queried programmatically through "
      "the NCBI E-utilities using a search string that combined the "
      "disease (free text plus its two most frequent MeSH headings), the "
      "tissue, the substance and its curated synonyms, and a "
      "control-group requirement (for example, 'control' or 'healthy "
      "volunteers'). Human studies were included by default and reviews "
      "were excluded. The number of retrieved controlled studies defined "
      "the control-study count; the subset of studies whose title or "
      "abstract additionally contained directional vocabulary "
      "(increased, decreased, elevated, reduced, higher, lower, altered, "
      "different, or derivatives) was recorded as the differential-study "
      "count, after removing records with explicit no-difference "
      "statements. The direction of change was tallied from the sixty "
      "highest-ranked abstracts of each substance, yielding a literature "
      "trend (predominantly up, predominantly down, mixed, or "
      "undetermined) with up to five example PMIDs retained for manual "
      "verification. This voting procedure is a bibliometric screen "
      "intended for hypothesis generation, not a formal meta-analysis."]),

    ("Substance matching",
     ["Because the same metabolite is named differently across resources, "
      "each substance was expanded into an alias set (English name, "
      "curated synonyms and trivial name), normalized (lower-cased with "
      "all non-alphanumeric characters removed, so that aggregate and "
      "structural lipid notations coincide, for example 'PC 34:1' and "
      "'PC(16:0/18:1)'), and matched to each database in three tiers of "
      "decreasing confidence: exact normalized equality, prefix match, "
      "and parenthetical abbreviation (for example, 'GABA' matching "
      "'gamma-Aminobutyric Acid (GABA)'). Free-text substring matching "
      "was deliberately avoided to prevent false positives of derivative "
      "molecules (for example, 'acetic acid' matching "
      "'3,4-dihydroxyphenylacetic acid'). Substances matched by at least "
      "one quantitative source received regional values with source "
      "priority MetaVision3D > ageing atlas > MBSMA; METASPACE matches "
      "were reported as detection counts."]),

    ("Regional quantification",
     ["MetaVision3D pixel intensities were reconstructed section by "
      "section and registered to the Allen CCF by automated orientation "
      "search followed by affine refinement; region-level intensities "
      "were computed as voxel-count-weighted means of twelve "
      "anterior-posterior bins and pooled across all four samples. "
      "Ageing-atlas concentrations were averaged across ages and sexes "
      "with replicate-number weighting, and MBSMA abundances were "
      "averaged across physiological states. Because the three resources "
      "use different units, each substance's regional profile was "
      "min-max scaled to its highest region (value 1), so that "
      "downstream analyses compare distribution patterns rather than "
      "absolute concentrations. Regions not covered by a substance's "
      "source atlas were imputed with per-region medians before model "
      "fitting."]),

    ("Self-supervised learning analysis",
     ["To test whether regional profiles carry information about the "
      "literature evidence, we embedded an optional self-supervised "
      "analysis adapted from the DTIAM framework (Lu Z. et al., Nature "
      "Communications 16:2548, 2025). Following the BERT "
      "masked-modelling principle, 15% of the values of each substance's "
      "regional profile were hidden and a small multilayer perceptron "
      "was trained to recover them while simultaneously solving three "
      "auxiliary tasks: classifying each hidden value into one of five "
      "quantile bins (cross-entropy loss; the model is rewarded for "
      "assigning high probability to the correct bin),",
      "FORMULA::L_tok = -(1/N) SUM_{i in mask} SUM_{j=1..V} y_ij log p_ij      (2)",
      "regressing the hidden value itself (mean-squared-error loss; the "
      "penalty grows with the square of the prediction error),",
      "FORMULA::L_val = (1/N) SUM_{i in mask} (y_i - y_hat_i)^2      (3)",
      "and predicting which of the reference databases contain the "
      "substance (binary cross-entropy loss):",
      "FORMULA::L_mem = -(1/M) SUM_{k=1..M} [y_k log p_k + (1-y_k) log(1-p_k)]      (4)",
      "Pre-training minimized the sum of the three losses,",
      "FORMULA::L_pre = L_tok + L_val + L_mem      (5)",
      "and the trained network's hidden activations served as a "
      "low-dimensional embedding of each substance. Region-by-region "
      "co-activation was summarized with scaled dot-product "
      "self-attention, which weights how strongly two brain regions "
      "share substance-level distribution patterns:",
      "FORMULA::Attention(Q, K, V) = softmax(Q K^T / sqrt(d)) V      (1)",
      "Finally, the embeddings were used to predict (a) the number of "
      "differential studies (regression) and (b) the literature "
      "direction, up versus down (binary classification), by a "
      "two-layer stacking ensemble in which base predictions are "
      "averaged out-of-fold over five repetitions of five-fold "
      "cross-validation and combined with the embeddings in a second "
      "layer:",
      "FORMULA::y_hat = g([z; OOF_1(z); OOF_2(z)])      (6)",
      "Model quality was assessed exclusively by out-of-fold "
      "predictions (Spearman correlation for regression; AUROC and AUPR "
      "for classification), that is, on data never used for model "
      "fitting; a random seed was fixed (42) for full reproducibility. "
      "This module adapts the DTIAM paradigm to small tabular datasets, "
      "and its metrics should be read as descriptive at typical sample "
      "sizes."]),

    ("Outputs and software",
     ["Each analysis returns the top five regions per substance with "
      "absolute and normalized values; hotspot regions, ranked by how "
      "many substances place them among their top three; a "
      "substance-by-region normalized matrix; per-database matching "
      "coverage with an explicit list of unmatched substances; "
      "per-substance filled Allen brain maps (sagittal and coronal); and "
      "a ten-sheet Excel workbook. Figures are provided in six journal "
      "colour palettes. MSPAN is implemented in Python 3.11 (pandas "
      "2.2.3, NumPy, SciPy, scikit-learn, SimpleITK, "
      "brainglobe-atlasapi, matplotlib, plotly, openpyxl, Streamlit and "
      "tkinter for the desktop application), runs locally without data "
      "upload, and requires internet access only for the optional "
      "PubMed queries."]),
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

    for i, (title, paras) in enumerate(SECTIONS, 1):
        hp = doc.add_paragraph()
        hr = hp.add_run(f"{i}. {title}")
        hr.bold = True
        hr.font.size = Pt(12)
        for p in paras:
            if p.startswith("FORMULA::"):
                fp = doc.add_paragraph()
                fr = fp.add_run(p[len("FORMULA::"):])
                fr.italic = True
                fr.font.name = "Times New Roman"
                fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                fp.paragraph_format.space_before = Pt(4)
                fp.paragraph_format.space_after = Pt(6)
                continue
            para = doc.add_paragraph(p)
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf = para.paragraph_format
            pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
            pf.line_spacing = 1.3
            pf.space_after = Pt(6)

    try:
        doc.save(OUT / "Methods_MSPAN_paper.docx")
    except PermissionError:
        doc.save(OUT / "Methods_MSPAN_paper_new.docx")

    md = ["# Materials and Methods",
          "", "*MSPAN: a Multi-omics Spatial Prediction framework for "
          "Amino acid and polyamine Networks*", ""]
    for i, (title, paras) in enumerate(SECTIONS, 1):
        md.append(f"## {i}. {title}")
        for p in paras:
            md.append(f"*{p[len('FORMULA::'):]}*"
                       if p.startswith("FORMULA::") else p)
            md.append("")
    (OUT / "Methods_MSPAN_paper.md").write_text("\n".join(md),
                                                encoding="utf-8")
    print("OK: Methods_MSPAN_paper.docx / .md")


if __name__ == "__main__":
    build()
