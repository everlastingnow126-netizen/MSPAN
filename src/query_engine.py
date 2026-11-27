# -*- coding: utf-8 -*-
"""
P6 查询引擎:物质搜索 + 分布查询 + 疾病对比 + MBSMA 跨库对照。
被 cli.py 与 app.py 共用。
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
REF = ROOT / "data" / "ref"

SAMPLE_LABEL = {
    "wt": "WT 野生型 #1",
    "wt2": "WT 野生型 #2",
    "5x": "5xFAD 阿尔茨海默",
    "gaa": "Gaa-/- 庞贝病",
}
OMIC_LABEL = {"lipid": "脂质组", "sm": "代谢物组"}

_cache = {}


def load_stats():
    """读取全部 region_stats parquet(带缓存)。"""
    if "stats" in _cache:
        return _cache["stats"]
    frames = []
    for p in sorted(PROC.glob("region_stats_*.parquet")) + sorted(
            PROC.glob("db/region_stats_*.parquet")):
        frames.append(pd.read_parquet(p))
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    _cache["stats"] = df
    return df


def load_mbsma():
    if "mbsma" in _cache:
        return _cache["mbsma"]
    p = PROC / "db" / "mbsma_regions.parquet"
    df = pd.read_parquet(p) if p.exists() else pd.DataFrame()
    _cache["mbsma"] = df
    return df


def mv3d_catalog():
    """MetaVision3D 侧的物质清单(物质名 × 样本 × omic)。"""
    stats = load_stats()
    if stats.empty:
        return pd.DataFrame()
    return (stats.groupby(["compound", "sample", "omic"], as_index=False)
                 .agg(n_rows=("mean", "size")))


def _norm(s: str) -> str:
    """统一化:去除所有非字母数字字符,便于跨命名风格匹配
    (PC 34:1 / PC(34:1) / PC-34:1 → pc341)。"""
    return re.sub(r"[^0-9a-z]+", "", str(s).lower())


def _tokens(name: str):
    return [t for t in re.split(r"[\s;:,/|]+", str(name).lower()) if t]


def search(term: str, limit: int = 30):
    """返回候选 DataFrame: source, name, matched, detail"""
    term = str(term).strip().lower()
    if not term:
        return pd.DataFrame()
    term_n = _norm(term)
    out = []

    stats = load_stats()
    if not stats.empty:
        cat = (stats.groupby("compound", as_index=False)
                    .agg(samples=("sample", lambda s: ",".join(sorted(set(s)))),
                         omics=("omic", lambda s: ",".join(sorted(set(s))))))
        for _, r in cat.iterrows():
            name_l = str(r.compound).lower()
            name_n = _norm(r.compound)
            if term in name_l or (term_n and term_n in name_n):
                score = 0 if name_n == term_n else (
                    1 if name_n.startswith(term_n) else 2)
                out.append({"source": "MetaVision3D", "name": r.compound,
                            "matched": r.compound,
                            "detail": f"样本 {r.samples} · {r.omics}",
                            "score": score})
        cat2 = (stats.groupby("compound_raw", as_index=False)
                     .agg(compound=("compound", "first")))
        for _, r in cat2.iterrows():
            name_n = _norm(r.compound_raw)
            if term_n and term_n in name_n and not any(
                    o["matched"] == r.compound_raw for o in out):
                out.append({"source": "MetaVision3D", "name": r.compound,
                            "matched": r.compound_raw, "detail": "原始列名匹配",
                            "score": 3})

    mb = load_mbsma()
    if not mb.empty:
        # 物质名字段按 ';' 分隔多别名;同时支持 HMDB/KEGG/mz 前缀
        uniq = mb[["metabolites", "hmdb", "kegg", "formula", "mz", "ion_mode",
                   "adduct"]].drop_duplicates()
        for _, r in uniq.iterrows():
            names = str(r.metabolites).split(";")
            hit = None
            for nm in names:
                nl = nm.strip().lower()
                if nl and term in nl:
                    hit = nm.strip() if nl == term or term in nl else None
                    if nl == term:
                        break
            if hit is None and str(r.hmdb).lower().find(term) >= 0:
                hit = f"{r.metabolites} (HMDB:{r.hmdb})"
            if hit is None and str(r.kegg).lower().find(term) >= 0:
                hit = f"{r.metabolites} (KEGG:{r.kegg})"
            if hit is None and term.replace(".", "") and str(r.mz).startswith(term):
                hit = f"{r.metabolites} (mz {r.mz})"
            if hit:
                out.append({"source": "MBSMA", "name": r.metabolites, "matched": hit,
                            "detail": f"mz {r.mz} · {r.ion_mode}{r.adduct}",
                            "score": 0 if term in [n.strip().lower() for n in names] else 2})

    df = pd.DataFrame(out)
    if df.empty:
        return df
    return df.sort_values("score").head(limit).reset_index(drop=True)


def query_mv3d(compound: str, samples=None, omics=None, region_level="major"):
    """某物质在 MetaVision3D 数据中的全部统计行。"""
    stats = load_stats()
    if stats.empty:
        return stats
    sel = stats[stats.compound == compound]
    if region_level != "all":
        sel = sel[sel.region_level == region_level]
    if samples:
        sel = sel[sel["sample"].isin(samples)]
    if omics:
        sel = sel[sel.omic.isin(omics)]
    return sel


def region_ranking(sel: pd.DataFrame, top_n=15):
    """每个 (sample,omic,level_type) 内,按 mean 排名的脑区表。"""
    rows = []
    for (sample, omic, lt), g in sel.groupby(["sample", "omic", "region_level"]):
        g = g[g.n_pixels >= 50].sort_values("mean", ascending=False)
        g = g.head(top_n)
        for i, (_, r) in enumerate(g.iterrows(), 1):
            rows.append({**r.to_dict(), "rank": i})
    return pd.DataFrame(rows)


def disease_comparison(sel: pd.DataFrame, level_type="coronal"):
    """对比 5x vs WT、gaa vs WT(同 omic 同层面同脑区)。"""
    d = sel[sel.region_level == level_type]
    if d.empty:
        return d
    wts = [s for s in ("wt", "wt2") if s in set(d["sample"])]
    out = []
    for (omic, region_level, region_key, ap_bin), g in d.groupby(
            ["omic", "region_level", "region_key", "ap_bin"]):
        w = g[g["sample"].isin(wts)]
        if w.empty:
            continue
        wt_mean = np.average(w["mean"], weights=w["n_pixels"])
        for _, r in g.iterrows():
            if r["sample"] in wts:
                continue
            fc = r["mean"] / wt_mean if wt_mean > 0 else np.nan
            out.append({"omic": omic, "region_level": region_level,
                        "region_key": r.region_key, "ap_bin": ap_bin,
                        "disease": r["sample"],
                        "mean_disease": r["mean"], "mean_wt": wt_mean,
                        "fold_change": fc,
                        "log2fc": np.log2(fc) if fc and fc > 0 else np.nan})
    return pd.DataFrame(out)


def disease_comparison_atlas(cstats_all: pd.DataFrame) -> pd.DataFrame:
    """疾病 vs WT(atlas 空间冠状聚合):5x/gaa 相对 WT 均值的 log2 倍数。"""
    if cstats_all.empty:
        return pd.DataFrame()
    import numpy as np
    out = []
    for (omic, region_key, ap_bin), g in cstats_all.groupby(
            ["omic", "region_key", "ap_bin"]):
        w = g[g["sample"].isin(["wt", "wt2"])]
        if w.empty:
            continue
        wt_mean = float(np.average(w["mean"], weights=w["n_voxels"]))
        for _, r in g.iterrows():
            if r["sample"] in ("wt", "wt2"):
                continue
            fc = r["mean"] / wt_mean if wt_mean > 0 else np.nan
            out.append({"omic": omic, "region_key": region_key, "ap_bin": ap_bin,
                        "disease": r["sample"], "mean_disease": r["mean"],
                        "mean_wt": wt_mean, "fold_change": fc,
                        "log2fc": np.log2(fc) if fc and fc > 0 else np.nan})
    return pd.DataFrame(out)


def mbsma_lookup(compound: str):
    """按物质名(或同义词组任一别名)匹配 MBSMA 行。"""
    mb = load_mbsma()
    if mb.empty:
        return mb
    key = str(compound).strip().lower()
    def has_key(group: str) -> bool:
        if str(group).strip().lower() == key:
            return True
        return key in [x.strip().lower() for x in str(group).split(";")]
    mask = mb.metabolites.map(has_key)
    return mb[mask]


def cross_match(compound: str):
    """MetaVision3D 物质名 ↔ MBSMA 物质名 的模糊对照。"""
    mb = load_mbsma()
    if mb.empty:
        return pd.DataFrame()
    t = set(_tokens(compound))
    best = []
    uniq = mb[["metabolites", "mz", "ion_mode", "adduct", "hmdb", "kegg",
               "formula"]].drop_duplicates()
    for _, r in uniq.iterrows():
        names = str(r.metabolites).split(";")
        for nm in names:
            tt = set(_tokens(nm))
            if not tt:
                continue
            inter = t & tt
            if inter and (inter == t or inter == tt or len(inter) >= min(2, len(t))):
                best.append({"mbsma_name": r.metabolites, "matched_token": ";".join(inter),
                             "mz": r.mz, "ion": f"{r.ion_mode}{r.adduct}",
                             "hmdb": r.hmdb, "kegg": r.kegg})
                break
    return pd.DataFrame(best)
