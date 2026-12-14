# MSPAN: a Multi-omics Spatial Prediction framework for Amino acid and polyamine Networks

The complete set of source code, Python scripts, and generated results supporting the findings of this manuscript has been made openly accessible in this GitHub repository.

![image](assets/MSPAN_overview.png)

---

### Repository contents

| Folder | Description |
|---|---|
| `src/` | Complete analysis pipeline (query engine, CCF registration, charting, DTIAM-style learning module, web UI, CLI) |
| `MSPAN/` | Desktop application, launch script, and Materials & Methods generators |
| `A-lib/` | Companion PubMed text-mining tool |
| `METHODS.md` | Full technical record of every pipeline stage, parameter and equation |

### Requirements

Python 3.11 (`pandas` pinned to 2.2.3):

```bash
py -3.11 -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
```

### Usage

```bash
# desktop application (recommended)
.venv/Scripts/pythonw MSPAN/mspan.py

# command line: online PubMed search or import a result Excel
.venv/Scripts/python src/lit_cli.py --disease depression --tissue serum --substances "glutamate, GABA"
.venv/Scripts/python src/lit_cli.py --excel "result.xlsx"

# web interface (optional)
.venv/Scripts/streamlit run src/app.py
```

Databases are rebuilt locally with the bundled import scripts — see the *Data acquisition* details in `METHODS.md`.
