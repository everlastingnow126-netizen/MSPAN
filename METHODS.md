# Materials and Methods — MSPAN full technical documentation

This document is the **complete technical record** of MSPAN (Multi-omics
Spatial Prediction framework for Amino acid and polyamine Networks),
complementing the condensed paper-style Methods (regenerable via
`MSPAN/make_methods*.py`). It specifies every parameter, threshold and
reproduction command so that all analyses can be rebuilt end-to-end.

---

## 1. System overview and code map

MSPAN links literature-scale evidence of disease-associated metabolic
alterations to the spatial organization of the mouse brain. A query
(disease × tissue × substance category/custom list, or an imported
result workbook of the companion A-lib miner) is processed by one
shared pipeline surfaced through three front-ends.

| Module | Role |
|---|---|
| `src/lit_bridge.py` | Literature→atlas engine: A-lib import/online search, alias expansion, three-tier matching, region-value assembly, 10-sheet report builder |
| `src/lit_charts.py` | Eight figure types; six journal colour palettes (`PALETTES`, switch via `set_palette`) |
| `src/lit_view.py` | Streamlit "Literature→Brain" view |
| `src/lit_cli.py` | Command-line batch mode |
| `src/mspan_ml.py` | DTIAM-adapted self-supervised learning module (Eqs. 1–6) |
| `src/mspan_maps.py` | Offscreen Allen 25 µm brain-map rendering (no Streamlit runtime) |
| `src/app.py`, `atlas_view.py`, `query_engine.py`, `render.py`, `overlay.py`, `plane_browser.py` | Atlas-overview web app, region rendering, cross-database query engine, CCF-registered montages/charts, multi-substance overlay, pixel browser |
| `src/import_*.py`, `parallel_download.py`, `rebuild_volumes.py`, `register_ccf.py`, `aggregate.py` | Database acquisition/rebuild |
| `MSPAN/mspan.py` | tkinter desktop application (Query / Results / Figures) |
| `A-lib/pubmed_meta_miner/` | Companion PubMed text-mining tool (imported at runtime by `lit_bridge.a_module()`) |

## 2. Software environment

* Python **3.11**; `pandas` pinned to **2.2.3** (pandas 3.x is
  incompatible with brainglobe-atlasapi 3.0.2).
* Key dependencies: NumPy, SciPy, scikit-learn, scikit-image,
  opencv-python-headless, SimpleITK, nibabel, pyarrow, plotly,
  matplotlib, streamlit, openpyxl, python-docx, requests, tqdm,
  brainglobe-atlasapi (`requirements.txt`).
* Random seed fixed at **42** for the learning module; all computations
  run locally — internet access is required only for PubMed queries and
  one-off database imports.

## 3. Data sources and provenance

| Resource | Content used | License / citation | Rebuild command |
|---|---|---|---|
| MetaVision3D (Zenodo 14212427) | Pixel-level MALDI-MSI, 110 substances × 4 samples (WT×2, 5xFAD, Gaa−/−), negative-ion mode, sagittal sections | CC BY 4.0; Ma X. et al. | `python src/parallel_download.py` then `bash src/build_samples.sh` |
| Ageing-brain atlas (Ding J. et al., Nat Commun 12:6021, 2021) | 853 metabolites × 10 regions × 4 ages (3/16/59/92 wk) × 2 sexes, ng/g fresh weight; supplementary MOESM6 of PMC8519999 | source publication | `python src/import_aging.py` (downloads supplementary zip from Europe PMC automatically) |
| MBSMA (Feng W. et al., Neuroscience Bulletin 2026) | 1,518 metabolite entries × 11 regions × 3 physiological states | source publication | `python src/import_mbsma.py` (frontend data chunks, see module docstring) |
| METASPACE (Alexandrov T. et al., Nat Methods 2021) | 76,767 annotations, 142 mouse-brain datasets, 24 reference databases; used for detection evidence only | open API, anonymous access | `python src/import_metaspace.py` |
| Allen Mouse Brain CCF (Wang Q. et al., Cell 2020) | 25 µm and 50 µm annotations; fine→major-division mapping (`data/ref/region_names.parquet`) | Allen Institute | downloaded automatically by brainglobe-atlasapi on first use |

After import, the literature→brain pipeline requires only
`data/processed/db` (~32 MB). MetaVision3D pixel volumes are required
additionally for the pixel browser and fine coronal warping.

## 4. Literature mining (A-lib engine)

* Query grammar per substance:
  `disease block AND tissue block AND substance block AND control block`,
  where the disease/tissue blocks combine title/abstract free text with
  the two most frequent MeSH headings; the substance block aggregates
  curated synonyms; the control block requires terms such as
  `control*`, `healthy volunteers`, `healthy subjects`.
* Defaults: human studies only; reviews/meta-analyses excluded;
  explicit no-difference statements removed from the differential set.
* **Control-study count** = retrieved controlled studies;
  **differential-study count** = subset whose title/abstract contains
  directional vocabulary (increased, decreased, elevated, reduced,
  higher, lower, altered, different + derivatives).
* Direction voting: up to **60** highest-ranked abstracts per substance
  (`MAX_DIRECTION_PAPERS`); trend = majority direction with a 1.5×
  dominance rule (predominantly up / predominantly down / mixed /
  undetermined). Up to 5 example PMIDs exported per substance.
* Rate limits: NCBI E-utilities allow ~3 requests/s without an API key
  and ~10 with one (optional field in all front-ends).
* Scope: this is a bibliometric screening vote for hypothesis
  generation — not a formal meta-analysis. PMIDs are always exported for
  manual verification.

## 5. Substance-name harmonization and matching

* Alias set = English name + curated synonyms + trivial name.
* Normalization: lowercase, remove all non-alphanumeric characters
  (`PC 34:1` ≡ `PC(16:0/18:1)`); database-side aliases additionally
  split on `;` and on parenthetical abbreviations
  (`gamma-Aminobutyric Acid (GABA)` → `GABA`).
* Matching tiers (per source, best wins): **0** exact normalized
  equality; **1** prefix (normalized length ≥ 3); **2** parenthetical
  abbreviation (alias length ≥ 2, matched inside brackets only).
  Free-text substring matching is **excluded by design** to avoid
  derivative false positives (e.g., `acetic acid` →
  `3,4-dihydroxyphenylacetic acid`, `4-heptanoyl butyric acid`).
* Quantitative source priority: **MetaVision3D > ageing atlas > MBSMA**;
  METASPACE presence reported as annotation/dataset counts only.
* Unmatched substances are listed explicitly in every report.

## 6. Spatial quantification

* MetaVision3D: per-section reconstruction → automated CCF registration
  (16 orientation hypotheses, brain-mask intersection-over-union window
  selection, centroid alignment, affine refinement in SimpleITK) →
  aggregation into **12 anterior-posterior bins** (voxel threshold
  ≥ 50 per region-bin) → region value = voxel-count-weighted mean of
  bin means, pooled across all four samples.
* Ageing atlas: concentrations pooled across ages and sexes with
  replicate-number weighting (`np.average`, weights = n).
* MBSMA: abundance averaged across the three physiological states.
* Cross-substance comparability: each profile min–max scaled to its
  maximal region (= 1); units are reported per source (MALDI intensity
  relative / ng g⁻¹ fresh weight / MBSMA relative abundance).
* Missing entries (region not covered by the substance's source atlas)
  are imputed with per-region medians before model fitting.

## 7. DTIAM-adapted self-supervised learning module

Adapted from Lu Z. et al., *Nature Communications* 16:2548 (2025);
equation numbers below are MSPAN's (original DTIAM numbers in
parentheses). Requires ≥ 6 located substances and ≥ 3 regions,
otherwise the module reports "insufficient data" and is skipped.

**(i) Masked multi-task pre-training.** 15% of each profile's entries
are masked (set to 0) and an MLP (hidden sizes 32-16, max_iter 5000)
reconstructs the full profile while optimizing three auxiliary losses:

* masked-token classification over V = 5 quantile bins (cross-entropy;
  DTIAM Eq. 4):

  `L_tok = -(1/N) SUM_{i in mask} SUM_{j=1..V} y_ij log p_ij   (1)`

* masked-value regression (mean squared error; DTIAM Eq. 5):

  `L_val = (1/N) SUM_{i in mask} (y_i - y_hat_i)^2   (2)`

* multi-label database-membership prediction (binary cross-entropy;
  DTIAM Eq. 6): each of M = 3 sources (MV3D / ageing / MBSMA) is
  predicted from the profile by logistic regression:

  `L_mem = -(1/M) SUM_{k=1..M} [y_k log p_k + (1-y_k) log(1-p_k)]   (3)`

* total pre-training objective (DTIAM Eq. 7):

  `L_pre = L_tok + L_val + L_mem   (4)`

Latent embeddings z = hidden activations of the reconstruction MLP.

**(ii) Self-attention map** over regional profiles (DTIAM Eqs. 1–3):

`Attention(Q, K, V) = softmax(Q K^T / sqrt(d)) V   (5)`

reported as a region-by-region co-activation heatmap.

**(iii) Stacked downstream prediction with repeated k-fold bagging.**
Tasks: (a) regression on log1p(differential studies) (ridge,
α = 1.0); (b) up/down direction classification (logistic regression;
≥ 3 substances per class required). Both use **5 repetitions × 5-fold
bagged out-of-fold averaging** (DTIAM Eq. 9), then a second stacking
layer concatenates embeddings with base OOF predictions (DTIAM Eq. 10):

`y_hat = g([z; OOF_1(z); OOF_2(z)])   (6)`

Evaluation is exclusively out-of-fold: Spearman correlation
(regression), AUROC and AUPR (classification). Note: this module adapts
the DTIAM paradigm to small tabular profiles — it is not the original
deep architecture; OOF metrics at typical sample sizes (tens of
substances) are descriptive.

## 8. Outputs

**Excel workbook (10 sheets):** Summary; Top regions; Matrix;
Hotspots; Coverage; ML embeddings; ML attention (regions);
ML predictions; ML metrics; Notes.

**Figures (8 types, 160 dpi PNG):** matrix heatmap; hotspot regions;
literature comparison (direction-coloured grouped bars); trend donut;
evidence scatter (log–log control vs differential, bubble size =
differential count); per-source coverage chart; ML embedding scatter;
ML attention heatmap. Plus per-substance Allen 25 µm filled brain maps
(sagittal + coronal, `mspan_maps.substance_png`).

**Colour palettes** (`lit_charts.PALETTES`): Classic (Nature), NPG,
AAAS (Science), Lancet, JAMA, NEJM — each defining trend colours
(up/down/mixed/none), a continuous colormap, control bars,
four-source categorical colours and an accent colour; selected in the
desktop app Query tab or via `set_palette()`.

## 9. Reproduction commands

```bash
# batch analysis (import or online search)
python src/lit_cli.py --excel "result.xlsx" [--all]
python src/lit_cli.py --disease depression --tissue serum \
    --category "Amino acids" --api-key XXX [--year-from 2010]

# desktop application / web UI
python MSPAN/mspan.py
streamlit run src/app.py

# regenerate Methods documents (docx + md)
python MSPAN/make_methods.py               # full 8-section version
python MSPAN/make_methods_paper.py          # concise biologist-facing version
python MSPAN/make_methods_short.py          # single condensed paragraph
python MSPAN/make_methods_oneparagraph.py  # one paragraph, display equations
python MSPAN/make_explainer_full.py         # layperson explainer (zh)
```

Every run writes `results/MSPAN_<timestamp>/` containing the workbook
and all figures; the desktop app writes `results/MSPAN_GUI_<timestamp>/`.

## 10. Limitations and caveats

1. Registration is affine; fine-region boundaries may deviate by 1–2
   Allen voxels (QC overlays are exported with every CLI query).
2. Cross-source intensities are not directly comparable; the pipeline
   therefore ranks and normalizes per substance rather than pooling
   absolute values.
3. MV3D data are single-hemisphere sagittal series: coronal signals
   appear on one side by design.
4. Literature statistics are text-mining votes; verify PMIDs before
   publication.
5. Learning-module OOF metrics at small sample sizes are descriptive.

## 11. References

1. Ma X, et al. MetaVision3D: automated framework for the generation of
   spatial metabolome atlas in 3D. Zenodo 14212427 (CC BY 4.0).
2. Wang Q, Ding S-L, et al. The Allen Mouse Brain Common Coordinate
   Framework: a 3D reference atlas. Cell. 2020;181(4):936-953.
3. Feng W, et al. MBSMA: a mouse brain spatial metabolome atlas.
   Neuroscience Bulletin. 2026.
4. Alexandrov T, et al. (Palazon AA, et al.) METASPACE: a knowledge-base
   of spatial metabolomes. Nature Methods. 2021;18:790-791.
5. Ding J, et al. A metabolome atlas of the aging mouse brain.
   Nature Communications. 2021;12:6021.
6. Lu Z, Song G, Zhu H, et al. DTIAM: a unified framework for predicting
   drug-target interactions, binding affinities and drug mechanisms.
   Nature Communications. 2025;16:2548.
7. NCBI Resource Coordinators. Database resources of the National Center
   for Biotechnology Information. Nucleic Acids Research.
   2024;52(D1):D33-D46.
