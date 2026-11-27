# -*- coding: utf-8 -*-
"""生成 MSPAN 论文用 Materials and Methods 文档 (docx + md)。

运行: .venv/Scripts/python MSPAN/make_methods.py
输出: MSPAN/Methods_MSPAN.docx / Methods_MSPAN.md
"""
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.shared import Pt, RGBColor

OUT = Path(__file__).resolve().parent

TITLE = ("Materials and Methods\n"
         "MSPAN: a Multi-omics Spatial Prediction framework for Amino acid "
         "and polyamine Networks")

SECTIONS = [
    ("Overview",
     ["MSPAN integrates literature-scale evidence of disease-associated "
      "metabolic alterations with four independent mouse-brain spatial "
      "metabolomic resources, and maps user-supplied substance lists onto "
      "anatomically parcellated brain regions. A query consists of a disease, "
      "a tissue or biofluid, and a substance category (or a custom substance "
      "list); the framework returns per-substance regional localization, "
      "hotspot regions, a substance-by-region matrix, and per-database "
      "matching coverage. MSPAN provides a web interface, a desktop "
      "application, and a command-line batch mode."]),

    ("Data sources",
     ["Spatial metabolome. Pixel-level matrix-assisted laser desorption/"
      "ionization mass spectrometry imaging (MALDI-MSI) intensities were "
      "obtained from the MetaVision3D resource (Ma X. et al.; Zenodo "
      "14212427; CC BY 4.0), comprising sagittal continuous sections of the "
      "mouse brain acquired in negative-ion mode for four samples (two "
      "wild-type, 5xFAD Alzheimer's disease model, and Gaa-/- Pompe disease "
      "model), with 110 annotated metabolites and lipids across lipidomic "
      "and small-molecule metabolomic acquisitions.",
      "Anatomical framework. Region annotations were taken from the Allen "
      "Mouse Brain Common Coordinate Framework (CCFv3) at 25 um and 50 um "
      "isotropic resolutions; fine structures were grouped into major "
      "divisions (isocortex, hippocampal formation, olfactory areas, "
      "cerebral nuclei, thalamus, hypothalamus, midbrain, pons, medulla, "
      "cerebellum, corpus callosum and fiber tracts, ventricular systems, "
      "and cortical subplate).",
      "Cross-referencing resources. (i) MBSMA (Feng W. et al., Neuroscience "
      "Bulletin, 2026): region-resolved abundances of 1,518 metabolite "
      "entries across 11 dissected brain regions under three physiological "
      "states (awake, inhalation anaesthesia, intraperitoneal anaesthesia). "
      "(ii) METASPACE (Alexandrov T. et al., Nature Methods, 2021): 142 "
      "publicly deposited mouse-brain MALDI-MSI datasets containing 76,767 "
      "annotations (10% FDR) and 9,366 distinct compound names from 24 "
      "reference databases (HMDB, LipidMaps, SwissLipids, CoreMetabolome, "
      "and others). (iii) The ageing mouse-brain metabolome atlas (Ding J. "
      "et al., Nature Communications 12:6021, 2021; Metabolomics Workbench "
      "PR001047/ST001637): absolute concentrations (ng/g fresh weight) of "
      "853 metabolites across 10 dissected regions, four ages (3, 16, 59, "
      "and 92 weeks) and both sexes."]),

    ("Literature mining",
     ["PubMed was queried programmatically through the NCBI E-utilities "
      "(esearch/efetch). Each query combined a disease block (title/abstract "
      "free text expanded with the two most frequent MeSH headings), a tissue "
      "block, a substance block assembled from curated synonyms, and a "
      "control-group filter (control*, healthy volunteers, healthy subjects, "
      "normal volunteers). Human studies were included by default; reviews "
      "and meta-analyses were excluded. The differential subset additionally "
      "required directional vocabulary (increased, decreased, elevated, "
      "reduced, higher, lower, altered, different, and derivatives) and "
      "excluded records with explicit no-difference statements. The "
      "direction of change was voted from the sixty highest-ranked abstracts "
      "per substance with sentence-level evidence extraction, and up to five "
      "example PMIDs were retained per substance. These counts represent a "
      "bibliometric screening consensus rather than a formal meta-analysis; "
      "all PMIDs are exported for manual verification."]),

    ("Substance-name harmonization and multi-database matching",
     ["Each queried substance was expanded into an alias set comprising its "
      "English name, curated synonyms, and Chinese trivial name. Names were "
      "normalized (lower-cased with all non-alphanumeric characters removed) "
      "so that aggregate and structural lipid notations coincide (for "
      "example, 'PC 34:1' and 'PC(16:0/18:1)'). Matching against each "
      "database proceeded in three tiers: exact normalized equality "
      "(score 0), prefix match (score 1), and parenthetical abbreviation "
      "(score 2; for example, 'GABA' against 'gamma-Aminobutyric Acid "
      "(GABA)'). Free-text substring matching was deliberately avoided to "
      "prevent derivative false positives (for example, 'acetic acid' "
      "against '3,4-dihydroxyphenylacetic acid' or '4-heptanoyl butyric "
      "acid'). A quantitative primary source was assigned by priority "
      "MetaVision3D > ageing atlas > MBSMA; METASPACE matches were reported "
      "as annotation and dataset counts only."]),

    ("Spatial quantification",
     ["MetaVision3D pixel intensities were reconstructed per section and "
      "registered to the Allen CCF using a hypothesis-driven alignment "
      "procedure (sixteen orientation hypotheses with brain-mask "
      "intersection-over-union window selection, centroid alignment, and "
      "affine refinement in SimpleITK). Registered substance volumes were "
      "aggregated into twelve anterior-posterior bins of the CCF annotation; "
      "region-level intensities were computed as voxel-count-weighted means "
      "of bin means and pooled across all four samples. Ageing-atlas "
      "concentrations were pooled across age and sex with replicate-number "
      "weighting. MBSMA values were averaged across the three physiological "
      "states. For cross-substance comparability, each substance's regional "
      "profile was min-max normalized to its highest region (value = 1)."]),

    ("Statistical outputs",
     ["For every query the framework reports: (i) the top five regions per "
      "substance with absolute and normalized values; (ii) hotspot regions, "
      "ranked by the number of differential substances that place the region "
      "within their top three; (iii) a substance-by-region normalized "
      "matrix rendered as an interactive heatmap; and (iv) per-database "
      "matching coverage together with an explicit list of unmatched "
      "substances. Multi-sheet Excel workbooks and publication-resolution "
      "figures (300-dpi PNG) are exported for all outputs."]),

    ("Self-supervised multi-task learning module (adapted from DTIAM)",
     ["To examine whether regional metabolite profiles carry information "
      "about literature-derived disease associations, we embedded a "
      "self-supervised multi-task learning module that adapts the DTIAM "
      "paradigm (Lu Z. et al., Nature Communications 16:2548, 2025) to the "
      "substance-by-region matrix. All equations below are numbered for "
      "MSPAN; their correspondences with the original DTIAM formulations "
      "are given in parentheses.",
      "(i) Masked multi-task pre-training. Each substance's normalized "
      "regional profile was treated as a token sequence. Following "
      "BERT-style corruption, 15% of the entries were masked (set to zero) "
      "and a multilayer perceptron (hidden sizes 32-16) was trained to "
      "reconstruct the full profile from the corrupted input. Three "
      "auxiliary losses were optimized jointly: a masked-token "
      "classification loss over V = 5 quantile value bins (cross-entropy; "
      "Eq. (2); corresponding to the masked language modelling loss, DTIAM "
      "Eq. 4),",
      "FORMULA::L_tok = -(1/N) SUM_i in mask SUM_(j=1..V) y_ij log p_ij      (2)",
      "a continuous masked-value regression loss (mean squared error; "
      "Eq. (3); corresponding to the molecular descriptor loss, DTIAM "
      "Eq. 5),",
      "FORMULA::L_val = (1/N) SUM_i in mask (y_i - y_hat_i)^2      (3)",
      "and a multi-label database-membership loss predicting which "
      "reference atlases contain the substance (binary cross-entropy; "
      "Eq. (4); corresponding to the functional-group loss, DTIAM Eq. 6):",
      "FORMULA::L_mem = -(1/M) SUM_(k=1..M) [y_k log p_k + (1-y_k) log(1-p_k)]      (4)",
      "The total pre-training objective is the unweighted sum of the three "
      "terms (Eq. (5); DTIAM Eq. 7):",
      "FORMULA::L_pre = L_tok + L_val + L_mem      (5)",
      "Latent substance embeddings z were taken as the hidden-layer "
      "activations of the reconstruction network. Entries missing because "
      "a region is not covered by the substance's primary source were "
      "imputed with per-region medians.",
      "(ii) Self-attention map. Region-level co-activation was quantified "
      "with scaled dot-product self-attention over the regional profiles "
      "(Eq. (1); DTIAM Eqs. 1-3), reported as a region-by-region attention "
      "matrix for interpretability:",
      "FORMULA::Attention(Q, K, V) = softmax(Q K^T / sqrt(d)) V      (1)",
      "(iii) Stacked downstream prediction with repeated k-fold bagging. "
      "Downstream tasks used the pre-trained embeddings as input: (a) a "
      "regression task predicting the log-transformed number of "
      "differential studies (analogue of binding-affinity prediction) and "
      "(b) a binary classification task predicting the literature "
      "direction of change (up versus down; analogue of "
      "mechanism-of-action prediction). Base predictors (ridge and "
      "logistic regression) were aggregated by out-of-fold averaging over "
      "five repetitions of five-fold bagging (DTIAM Eq. 9); a second "
      "stacking layer concatenated the embeddings with the base "
      "out-of-fold predictions (Eq. (6); DTIAM Eq. 10):",
      "FORMULA::y_hat = g([z; OOF_1(z); OOF_2(z)])      (6)",
      "Generalization was assessed exclusively by out-of-fold metrics: "
      "Spearman correlation for the regression task and AUROC/AUPR for "
      "classification, following the original benchmark protocol.",
      "The module was implemented with scikit-learn 1.9 and NumPy (fixed "
      "random seed 42) and is exported with the standard MSPAN report "
      "(embedding scatter plot, attention heatmap, prediction table, and "
      "metric table). This module adapts the DTIAM paradigm to small "
      "tabular regional profiles; it is not a reimplementation of the "
      "original deep architecture, and out-of-fold metrics at the current "
      "sample size should be interpreted descriptively."]),

    ("Software and availability",
     ["MSPAN is implemented in Python 3.11 and relies on pandas 2.2.3, "
      "NumPy, SciPy, SimpleITK, brainglobe-atlasapi, scikit-image, "
      "scikit-learn, Plotly, Matplotlib, openpyxl and Streamlit. It is "
      "distributed in three interchangeable forms over one shared code "
      "base: a desktop application (tkinter; Windows 10/11, approximately "
      "4 GB RAM), a self-contained portable edition that runs on any "
      "64-bit Windows PC without installation, and a command-line batch "
      "mode. All analyses run locally and require no data upload; "
      "literature queries are the only component requiring internet "
      "access (NCBI E-utilities)."]),

    ("References",
     ["1. Ma X, et al. MetaVision3D: an automated framework for the "
      "generation of spatial metabolome atlases in 3D. Zenodo 14212427 "
      "(CC BY 4.0).",
      "2. Wang Q, Ding SL, et al. The Allen Mouse Brain Common Coordinate "
      "Framework: a 3D reference atlas. Cell. 2020;181(4):936-953.",
      "3. Feng W, et al. MBSMA: a mouse brain spatial metabolome atlas. "
      "Neuroscience Bulletin. 2026.",
      "4. Palazon AA, et al. METASPACE: a knowledge-base of spatial "
      "metabolomes. Nature Methods. 2021;18(7):790-791.",
      "5. Ding J, et al. A metabolome atlas of the aging mouse brain. "
      "Nature Communications. 2021;12:6021.",
      "6. Lu Z, Song G, Zhu H, et al. DTIAM: a unified framework for "
      "predicting drug-target interactions, binding affinities and drug "
      "mechanisms. Nature Communications. 2025;16:2548.",
      "7. NCBI Resource Coordinators. Database resources of the National "
      "Center for Biotechnology Information. Nucleic Acids Research. "
      "2024;52(D1):D33-D46."]),
]


def build_docx():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(11)

    h = doc.add_paragraph()
    r = h.add_run("Materials and Methods")
    r.bold = True
    r.font.size = Pt(15)
    h.alignment = WD_ALIGN_PARAGRAPH.CENTER

    h2 = doc.add_paragraph()
    r2 = h2.add_run("MSPAN: a Multi-omics Spatial Prediction framework "
                    "for Amino acid and polyamine Networks")
    r2.italic = True
    r2.font.size = Pt(12)
    h2.alignment = WD_ALIGN_PARAGRAPH.CENTER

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
        doc.save(OUT / "Methods_MSPAN.docx")
    except PermissionError:
        # 文件被 Word 打开时写到备用名
        doc.save(OUT / "Methods_MSPAN_unified.docx")


def build_md():
    lines = ["# Materials and Methods",
             "*MSPAN: a Multi-omics Spatial Prediction framework for "
             "Amino acid and polyamine Networks*", ""]
    for i, (title, paras) in enumerate(SECTIONS, 1):
        lines.append(f"## {i}. {title}")
        for p in paras:
            if p.startswith("FORMULA::"):
                lines.append("*" + p[len("FORMULA::"):] + "*")
            else:
                lines.append(p)
            lines.append("")
    (OUT / "Methods_MSPAN.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    build_docx()
    build_md()
    print("OK:", OUT / "Methods_MSPAN.docx")
    print("OK:", OUT / "Methods_MSPAN.md")
