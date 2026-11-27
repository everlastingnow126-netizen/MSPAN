# -*- coding: utf-8 -*-
"""MSPAN command line: literature mining (A-lib) × brain atlas batch pipeline.

Usage:
  # Import an existing A-lib result Excel (offline)
  python src/lit_cli.py --excel "A-lib/Results/PubMed_*.xlsx"

  # Or run the PubMed search online (same parameters as the A-lib CLI)
  python src/lit_cli.py --disease "major depressive disorder" --tissue serum \
      --category 氨基酸类 --api-key XXX

Output results/MSPAN_<timestamp>/:
  MSPAN_report.xlsx (multi-sheet) + matrix_heatmap.png
  + hotspot_regions.png + literature_comparison.png
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import lit_bridge as lb
import lit_charts as lc
import mspan_ml as ml

ROOT = lb.ROOT
RESULTS = ROOT / "results"


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="MSPAN: literature-to-atlas batch pipeline")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--excel", help="A-lib result Excel path (offline)")
    src.add_argument("--disease", help="Disease (zh/en, online search)")
    ap.add_argument("--tissue", default="serum", help="Tissue (default serum)")
    ap.add_argument("--category", default="Amino acids",
                    help="Substance category (built-in A-lib category name)")
    ap.add_argument("--substances", default="",
                    help="Custom substance list (comma separated)")
    ap.add_argument("--all", action="store_true",
                    help="Include substances with 0 differential studies")
    ap.add_argument("--include-animals", action="store_true",
                    help="Do not restrict to human studies")
    ap.add_argument("--keep-reviews", action="store_true",
                    help="Keep reviews/meta-analyses")
    ap.add_argument("--keep-negation", action="store_true",
                    help="Keep explicit no-difference statements")
    ap.add_argument("--year-from", default="")
    ap.add_argument("--year-to", default="")
    ap.add_argument("--api-key", default="")
    ap.add_argument("--out", default="",
                    help="Output directory (default results/MSPAN_<stamp>)")
    args = ap.parse_args(argv)

    if args.excel:
        res = lb.parse_result_excel(args.excel)
        label = " × ".join(x for x in [res["meta"].get("disease", ""),
                                       res["meta"].get("tissue", ""),
                                       res["meta"].get("category", "")] if x) \
            or Path(args.excel).stem
    else:
        if not args.disease:
            ap.error("choose one of --excel / --disease")
        cat = "Custom" if args.substances else args.category
        res = lb.run_pubmed(
            args.disease, args.tissue, cat, args.substances,
            humans_only=not args.include_animals,
            exclude_reviews=not args.keep_reviews,
            filter_negation=not args.keep_negation,
            year_from=args.year_from, year_to=args.year_to,
            api_key=args.api_key, log=print)
        label = " × ".join(x for x in [res["meta"].get("disease", ""),
                                       res["meta"].get("tissue", ""),
                                       res["meta"].get("category", "")] if x)

    subs = res["substances"]
    print(f"\n=== {label} · {len(subs)} substances ===")
    if not args.all:
        subs = subs[subs["diff"] > 0]
        print(f"Differential-only filter: {len(subs)} remaining")
    if subs.empty:
        print("Nothing to analyse (--all includes zero-diff substances)")
        return 1

    rep = lb.build_report(
        subs, top_n=5,
        progress=lambda i, n, s: print(f"  [{i}/{n}] {s}", flush=True))

    tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(args.out) if args.out else RESULTS / f"MSPAN_{tag}"
    out.mkdir(parents=True, exist_ok=True)

    # DTIAM-style machine-learning module (appended as extra sheets + PNGs)
    print("Running DTIAM-style learning module…")
    try:
        ml_out = ml.run_ml(rep["Matrix"], rep["Summary"])
        if "ML note" in ml_out:
            print("  ", ml_out["ML note"].iloc[0, 0])
        else:
            lc.ml_embedding_png(ml_out["ML embeddings"],
                                out / "ml_embedding.png",
                                ml_out["_pc_explained"])
            lc.ml_attention_png(ml_out["ML attention (regions)"],
                                out / "ml_attention.png")
            for k, v in ml_out.items():
                if not k.startswith("_"):
                    rep[k] = v
            for _, m in ml_out["ML metrics"].iterrows():
                print(f"   {m['Metric']}: {m['Value']:.3f}")
    except Exception as exc:
        print("   ML module skipped:", exc)

    lb.export_excel(out / "MSPAN_report.xlsx", rep, label=label)
    if not rep["Matrix"].empty:
        lc.matrix_png(rep["Matrix"], out / "matrix_heatmap.png")
    if not rep["Hotspots"].empty:
        lc.hotspot_png(rep["Hotspots"], out / "hotspot_regions.png")
    if not rep["Summary"].empty:
        lc.diff_bar_png(rep["Summary"], out / "literature_comparison.png")
        lc.trend_donut_png(rep["Summary"], out / "trend_donut.png")
        lc.evidence_scatter_png(rep["Summary"],
                                out / "evidence_scatter.png")
    if not rep["Coverage"].empty:
        lc.coverage_png(rep["Coverage"], out / "coverage_chart.png")

    sm = rep["Summary"]
    located = int((sm["Primary source"] != "Not found").sum())
    print(f"\nLocated {located}/{len(sm)} substances; output {out}")
    print("\nTop substances (by differential studies):")
    for _, r in sm.sort_values("Differential studies", ascending=False) \
            .head(5).iterrows():
        top = str(r["Top regions"])
        top = (top[:60] + "…") if len(top) > 60 else top
        print(f"  {r['Substance']:<22} diff {r['Differential studies']:>3}  "
              f"{r['Trend'] or '-':<24} src={r['Primary source']:<12} {top}")
    if rep["_unmatched"]:
        print("Unmatched in all sources:", ", ".join(rep["_unmatched"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
