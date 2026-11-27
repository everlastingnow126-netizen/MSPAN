# -*- coding: utf-8 -*-
"""
剖析 MetaVision3D 逐像素 CSV(Zenodo 14212427)的结构,
生成物质目录与几何信息,供后续重建/配准/聚合使用。

用法:
  python src/profile_data.py            # 剖析 data/raw 下全部已解压样本
  python src/profile_data.py wt2        # 只剖析某样本
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "ref"

SAMPLES = ["wt", "wt2", "5x", "gaa"]
OMICS = ["lipid", "sm"]

# 已知可能的元数据列名(不同样本可能略有差异,剖析时打印确认)
META_CANDIDATES = ["Unnamed: 0", "spotId", "spot_id", "tissue_id", "x", "y", "z",
                   "Date", "slide_id", "sample_id", "row", "col"]


def find_csvs(sample: str):
    """定位样本的 pbp CSV 与 shell CSV。"""
    hits = list(RAW.rglob(f"*{sample}*/*pbp*.csv")) + list(RAW.rglob(f"*{sample}*.csv"))
    hits += list(RAW.rglob(f"**/{sample}/**/*pbp*.csv"))
    out = {"pbp": {}, "shell": {}}
    for p in sorted(set(hits)):
        low = p.name.lower()
        for omic in OMICS:
            if f"_{omic}_" in low:
                out["pbp"][omic] = p
        if "shell" in low:
            out["shell"] = p
    return out


def profile_pbp_csv(path: Path, n_head: int = 3):
    """读头部若干行,返回列结构信息。"""
    head = pd.read_csv(path, nrows=n_head)
    cols = head.columns.tolist()
    # 判定元数据列(已知列名 / Unnamed 残留索引 / 非数值列)
    meta_cols = []
    for c in cols:
        if c in META_CANDIDATES or c.startswith("Unnamed:"):
            meta_cols.append(c)
        elif not pd.api.types.is_numeric_dtype(head[c]):
            meta_cols.append(c)
    return cols, meta_cols, head


def count_rows(path: Path) -> int:
    """快速统计行数(按块读 tissue_id 列)。"""
    cnt = 0
    for chunk in pd.read_csv(path, usecols=["tissue_id"], chunksize=2_000_000):
        cnt += len(chunk)
    return cnt


def main():
    only = sys.argv[1:] or SAMPLES
    REF.mkdir(parents=True, exist_ok=True)
    catalog = {}

    for sample in only:
        found = find_csvs(sample)
        print(f"\n===== {sample} =====")
        print("pbp:", {k: str(v.name) for k, v in found["pbp"].items()})
        print("shell:", str(found["shell"].name) if found["shell"] else None)
        info = {"pbp": {}, "shell": str(found["shell"]) if found["shell"] else None}

        for omic, path in found["pbp"].items():
            cols, meta_cols, head = profile_pbp_csv(path)
            compounds = [c for c in cols if c not in meta_cols]
            print(f"[{omic}] 文件 {path.name}, 大小 {path.stat().st_size/1e6:.0f}MB")
            print(f"  总列数 {len(cols)}, 元数据列 {meta_cols}")
            print(f"  前 5 列: {cols[:5]}")
            print(f"  物质列数 {len(compounds)}, 前 5 个物质: {compounds[:5]}")
            print(f"  头部 tissue_id 取值: {sorted(head['tissue_id'].unique().tolist()) if 'tissue_id' in head else 'N/A'}")
            if {"x", "y"}.issubset(head.columns):
                print(f"  x 范围 {head['x'].min()}~{head['x'].max()}, y 范围 {head['y'].min()}~{head['y'].max()}")

            n_rows = count_rows(path)
            print(f"  总像素行数 {n_rows:,}")

            # 全量 tissue_id 统计(按块)
            tcounts = pd.read_csv(path, usecols=["tissue_id"], chunksize=2_000_000)
            vc = pd.concat([c["tissue_id"].value_counts() for c in tcounts]).groupby(level=0).sum()
            vc = vc.sort_index()
            print(f"  切片数 {len(vc)}, 每切片像素 min/中位/max: "
                  f"{vc.min():.0f}/{vc.median():.0f}/{vc.max():.0f}")
            print(f"  tissue_id 顺序(前12): {vc.index.tolist()[:12]} ... (后6): {vc.index.tolist()[-6:]}")

            info["pbp"][omic] = {
                "file": str(path),
                "columns": cols,
                "meta_cols": meta_cols,
                "compounds": compounds,
                "n_rows": int(n_rows),
                "n_sections": int(len(vc)),
                "section_pixel_counts": {str(k): int(v) for k, v in vc.items()},
            }

        catalog[sample] = info

    out = REF / "data_profile.json"
    out.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n已写出 {out}")

    # 物质目录(名称清洗)
    rows = []
    def clean_name(c: str) -> str:
        s = str(c).strip()
        s = re.sub(r"_\d+$", "", s)              # 去掉 _1 后缀
        s = re.sub(r"\.+$", "", s)
        m = re.match(r"^(.*?)\.*(\d+)\.(\d+)$", s)   # LPA.18.1 / LPA..20.4 → LPA 18:1
        if m and m.group(1).strip(". "):
            base = re.sub(r"\.+", " ", m.group(1)).strip()
            return f"{base} {m.group(2)}:{m.group(3)}"
        s = s.replace(".", " ").strip()
        s = re.sub(r"\s+", " ", s)
        return s

    for sample, info in catalog.items():
        for omic, meta in info["pbp"].items():
            for c in meta["compounds"]:
                rows.append({"sample": sample, "omic": omic,
                             "raw_name": c, "clean_name": clean_name(c)})
    df = pd.DataFrame(rows)
    df.to_parquet(REF / "compound_catalog.parquet", index=False)
    print(f"物质目录 {len(df)} 条 -> {REF/'compound_catalog.parquet'}")
    print(df.head(8).to_string())


if __name__ == "__main__":
    main()
