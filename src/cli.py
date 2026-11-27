# -*- coding: utf-8 -*-
"""
P7 命令行入口:
  python src/cli.py "物质名"                       # 搜索并查询
  python src/cli.py "ATP" --out results/atp --top 15
  python src/cli.py --list "LPA"                  # 只列出候选
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import query_engine as qe  # noqa: E402
import render as rd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser(description="小鼠脑代谢物分布查询 (MetaVision3D + MBSMA)")
    ap.add_argument("query", nargs="?", help="物质名称/HMDB/KEGG/mz")
    ap.add_argument("--list", action="store_true", help="只列出搜索候选")
    ap.add_argument("--out", default=None, help="输出目录 (默认 results/<物质名>_<时间戳>)")
    ap.add_argument("--samples", default="wt,wt2,5x,gaa", help="样本筛选")
    ap.add_argument("--omics", default="lipid,sm", help="omics 筛选")
    ap.add_argument("--top", type=int, default=15, help="排名表 Top N")
    ap.add_argument("--levels-img", type=int, default=8, help="矢状热图张数")
    ap.add_argument("--no-images", action="store_true")
    args = ap.parse_args()

    if not args.query:
        ap.error('请提供物质名称,如: python src/cli.py "LPA 18:1"')
    out = Path(args.out) if args.out else ROOT / "results" / f"{args.query}_{time.strftime('%Y%m%d_%H%M%S')}"
    out.mkdir(parents=True, exist_ok=True)

    cand = qe.search(args.query)
    if cand.empty:
        print(f"未找到与 “{args.query}” 匹配的物质。")
        return
    print(f"搜索 “{args.query}” 候选:")
    print(cand[["source", "name", "matched", "detail"]].to_string(index=False,
                                                                 max_colwidth=60))
    if args.list:
        return

    mv = cand[cand.source == "MetaVision3D"]
    if not mv.empty:
        compound = mv.iloc[0]["name"]
        stats = qe.load_stats()
        have = set(map(tuple, stats[stats.compound == compound][["sample", "omic"]]
                       .drop_duplicates().values)) if not stats.empty else set()
        samples = [s.strip() for s in args.samples.split(",") if s.strip()]
        omics = [o.strip() for o in args.omics.split(",") if o.strip()]

        cstats_frames, rank_frames = [], []
        for sample in samples:
            for omic in omics:
                if (sample, omic) not in have:
                    continue
                raw = stats[(stats.compound == compound)
                            & (stats["sample"] == sample)
                            & (stats.omic == omic)].compound_raw.iloc[0]
                print(f"\n=== {qe.SAMPLE_LABEL.get(sample, sample)} · "
                      f"{qe.OMIC_LABEL.get(omic, omic)} ===")
                # 矢状热图
                sel = qe.query_mv3d(compound, samples=[sample], omics=[omic],
                                    region_level="major")
                if not args.no_images and not sel.empty:
                    secs = sorted(sel.section_ord.unique())
                    picks = [secs[i] for i in np.linspace(
                        0, len(secs) - 1, min(args.levels_img, len(secs))).astype(int)]
                    rd.section_montage(sample, omic, raw, compound,
                                       sorted(set(picks)),
                                       out / f"矢状_{sample}_{omic}.png")
                    print("  已生成 矢状热图")
                # 真冠状面(Allen 空间)
                cstats = rd.coronal_stats(sample, omic, raw)
                cstats_frames.append(cstats)
                if not args.no_images:
                    rd.coronal_montage(sample, omic, raw,
                                       out / f"冠状_{sample}_{omic}.png")
                    print("  已生成 冠状面图")
                # 排名(全 AP 汇总)
                tot = (cstats.groupby("region_key", as_index=False)
                             .agg(n_voxels=("n_voxels", "sum")))
                tot = tot[tot.n_voxels >= 200]
                mean_by = cstats.groupby("region_key").apply(
                    lambda g: np.average(g["mean"], weights=g["n_voxels"]),
                    include_groups=False).rename("mean")
                tot = tot.join(mean_by, on="region_key").sort_values(
                    "mean", ascending=False).head(args.top)
                tot.insert(0, "rank", range(1, len(tot) + 1))
                tot.insert(0, "sample", sample)
                tot.insert(1, "omic", omic)
                rank_frames.append(tot)
                top5 = tot.head(5)
                print("  全脑汇总 Top5 脑区:")
                for _, r in top5.iterrows():
                    print(f"   {r.region_key:<8} 均值 {r['mean']:.3g}")

        cstats_all = pd.concat(cstats_frames, ignore_index=True) if cstats_frames else pd.DataFrame()
        rank = pd.concat(rank_frames, ignore_index=True) if rank_frames else pd.DataFrame()
        if not cstats_all.empty:
            cstats_all.to_csv(out / "冠状_脑区强度.csv", index=False, encoding="utf-8-sig")
            if not args.no_images:
                for sample in cstats_all["sample"].unique():
                    rd.level_region_matrix_chart(cstats_all, sample,
                                                 out / f"矩阵_{sample}.png")
        if not rank.empty:
            rank.to_csv(out / "脑区排名.csv", index=False, encoding="utf-8-sig")
            if not args.no_images:
                rd.ranking_chart(rank, out / "排名.png")

        comp = qe.disease_comparison_atlas(cstats_all)
        if not comp.empty:
            comp.to_csv(out / "疾病对比.csv", index=False, encoding="utf-8-sig")
            if not args.no_images:
                rd.comparison_chart(comp, out / "疾病对比.png")

        sheets = {
            "冠状层面脑区强度": cstats_all,
            "脑区排名": rank,
            "疾病对比": comp,
            "矢状明细": qe.query_mv3d(compound, region_level="all").drop(
                columns=["compound_raw"], errors="ignore"),
            "MBSMA跨库对照": qe.cross_match(compound),
        }
        rd.export_excel(out / f"{compound}_汇总.xlsx", sheets)
        print(f"\nExcel: {out / (str(compound) + '_汇总.xlsx')}")

    mb = cand[cand.source == "MBSMA"]
    if not mb.empty:
        name = mb.iloc[0]["name"]
        rows = qe.mbsma_lookup(name)
        if not rows.empty:
            piv = rows.pivot_table(index="region_name", columns="condition_label",
                                   values="mean", aggfunc="mean")
            print(f"\n【MBSMA】各脑区平均丰度:")
            print(piv.to_string())
            rows.to_csv(out / "MBSMA对照.csv", index=False, encoding="utf-8-sig")

    print(f"\n全部输出已保存到: {out}")


if __name__ == "__main__":
    main()
