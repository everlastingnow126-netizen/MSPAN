# MSPAN 🐭🧠

**M**ulti-omics **S**patial **P**rediction framework for **A**mino acid and
polyamine **N**etworks

MSPAN links literature-scale evidence of disease-associated metabolic
alterations to the spatial organization of the mouse brain. Give it a
*disease × tissue × substance* question — or a PubMed text-mining result
workbook from the companion A-lib tool — and MSPAN matches every substance
against four brain-metabolomic resources, returns **which brain regions**
each substance lives in, computes summary statistics, and renders
publication-ready figures including per-substance Allen-CCF brain maps.

This repository contains **source code and documentation only** (≈0.5 MB,
no data files). Databases are rebuilt with the included import scripts —
see *Data acquisition* below.

```
query:  depression × serum × amino acids
   ↓ PubMed mining (direction voting)          ↓ substance-name harmonization
   ↓ MetaVision3D / aging atlas / MBSMA / METASPACE  → Allen CCF registration
output: per-substance top regions · hotspot regions · substance×region matrix
        per-source coverage · DTIAM-style self-supervised learning module
        brain maps (sagittal + coronal) · 10-sheet Excel report
```

## Highlights

- **Literature → brain, automated** — NCBI E-utilities queries with
  MeSH expansion, control-group filters and abstract direction voting;
  every claim traceable to exported PMIDs.
- **Four-database harmonization** — normalized / prefix / abbreviation
  matching (no free-text substring matches: avoids derivative false
  positives such as acetic acid → 3,4-dihydroxyphenylacetic acid).
- **DTIAM-style learning module** — masked multi-task pre-training
  (3 auxiliary losses), scaled dot-product self-attention map, bagged
  k-fold stacked out-of-fold prediction, adapted from
  [DTIAM](https://doi.org/10.1038/s41467-025-57828-0)
  (Lu Z. et al., *Nat Commun* 16:2548, 2025).
- **Publication-ready output** — 8 chart types, six journal colour
  palettes (NPG / AAAS / Lancet / JAMA / NEJM / Classic), per-substance
  Allen 25 µm brain maps, 10-sheet Excel, English-only.
- **Three front-ends, one code base** — desktop app, web UI, command line.

## Repository layout

```
├─ src/                    core pipeline
│   ├─ lit_bridge.py           literature→atlas engine (matching, reports)
│   ├─ lit_charts.py           8 chart types + 6 journal palettes
│   ├─ lit_view.py             web "Literature→Brain" view
│   ├─ lit_cli.py              command-line batch mode
│   ├─ mspan_ml.py             DTIAM-style learning module
│   ├─ mspan_maps.py           offscreen Allen brain-map rendering
│   ├─ app.py / atlas_view.py / query_engine.py / render.py ...
│   └─ import_*.py             database import scripts (see below)
├─ MSPAN/
│   ├─ mspan.py               tkinter desktop app (Query/Results/Figures)
│   ├─ Launch_MSPAN.bat       Windows launcher
│   └─ make_methods*.py       Methods-document generators (docx/md)
├─ A-lib/pubmed_meta_miner/  companion PubMed mining tool
├─ requirements.txt  LICENSE  README.md
```

## Installation

```bash
git clone <this-repo-url> MSPAN
cd MSPAN
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
# python3.11 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip install -r "A-lib/pubmed_meta_miner/requirements.txt"
```

- Python **3.11**; `pandas` pinned to **2.2.3** (3.x conflicts with
  brainglobe-atlasapi 3.0.2).
- The Allen 25 µm atlas downloads automatically on first use
  (≈300 MB, one-off, then cached in the user profile).

## Data acquisition (code-only repo)

All databases are rebuilt locally with the bundled import scripts:

| Database | What it provides | How to obtain |
|---|---|---|
| MetaVision3D pixel volumes | 110 substances × 4 samples (WT×2, 5xFAD, Gaa−/−), MALDI-MSI | `.venv/Scripts/python src/parallel_download.py` (Zenodo 14212427, CC BY 4.0) then `bash src/build_samples.sh` |
| Ageing-brain atlas | 853 metabolites × 10 regions × 4 ages × 2 sexes, ng/g | `import_aging.py` — downloads supplementary files from Europe PMC (PMC8519999) automatically |
| MBSMA | 1,518 entries × 11 regions × 3 states | fetch the frontend data chunks as described in `src/import_mbsma.py` docstring, then run the script |
| METASPACE annotations | 142 mouse-brain datasets, 76,767 annotations | `.venv/Scripts/python src/import_metaspace.py` (public GraphQL API, anonymous OK) |
| Allen CCF reference | region names / major-group mapping | downloaded automatically by brainglobe-atlasapi |

The literature→brain pipeline (`lit_cli.py`, desktop app) runs fully once
`data/processed/db` is rebuilt by the import scripts; MetaVision3D pixel
volumes are additionally required only for pixel browsing and fine
coronal warping.

## Usage

**Desktop application (recommended)**

```bash
.venv/Scripts/pythonw MSPAN/mspan.py     # or double-click MSPAN/Launch_MSPAN.bat
```

Tab ① *Query* — online PubMed search (disease × tissue × category or
custom list, optional NCBI API key) or import an A-lib result Excel; pick
a journal colour palette. Tab ② *Results* — click a substance row for its
top regions + brain map; overview chart strip (click to enlarge).
Tab ③ *Figures* — browse every figure, 💾 save-as to any location.

**Command line (batch)**

```bash
.venv/Scripts/python src/lit_cli.py --disease depression --tissue serum \
    --substances "glutamate, GABA"
.venv/Scripts/python src/lit_cli.py --excel "A-lib result.xlsx"
```

Outputs: `results/MSPAN_<timestamp>/` — `MSPAN_report.xlsx` (10 sheets)
plus matrix heatmap, hotspots, literature comparison, trend donut,
evidence scatter, coverage chart, ML embedding/attention and
per-substance brain maps.

**Web UI (optional)**

```bash
.venv/Scripts/streamlit run src/app.py
```

## Methods for publications

Two levels of documentation are provided:

* **[METHODS.md](METHODS.md)** — the complete technical record of every
  pipeline stage, parameter, threshold, equation and reproduction
  command (for this repository's users and for reviewers).
* **`python MSPAN/make_methods_paper.py`** — regenerates the concise,
  biologist-facing Materials & Methods draft for the manuscript
  (docx + md; 7 sections, equations (1)–(6) each followed by a
  plain-language reading).

Additional variants: `make_methods.py` (full 8-section docx),
`make_methods_short.py` (single condensed paragraph) and
`make_methods_oneparagraph.py` (one paragraph, display equations
preserved verbatim).

*Note on non-ASCII content:* all documentation and the user interface
are English. Source files contain some non-ASCII characters in two
places only: inline code comments, and the curated Chinese-to-English
disease/tissue/substance dictionaries inside `A-lib` (they enable
querying PubMed with Chinese clinical terms, e.g. the Chinese name
for depression; the dictionaries are functional data, and all outputs
remain English).

## Citation & license

Code: MIT. Cite the underlying resources in any derived work (see the
data-attribution notice in `LICENSE`): MetaVision3D, Allen CCF, MBSMA,
METASPACE, the ageing-brain metabolome atlas, and — for the learning
module — DTIAM (Lu Z. et al., *Nature Communications* 16:2548, 2025).
