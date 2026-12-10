# -*- coding: utf-8 -*-
"""A库(PubMed 文献挖掘) × B库(脑代谢图谱) 整合桥。

A库: Desktop/A库/pubmed_meta_miner/pubmed_meta_miner.py
     疾病×组织×物质类别 → 每物质差异文献数/趋势 的文献投票统计。
B库: 本项目, 小鼠脑空间代谢图谱(MV3D/衰老图谱/MBSMA/METASPACE)。

本模块负责:
  parse_result_excel  读 A库 结果 Excel → 物质表 + 检索设置标签
  run_pubmed          在线调 A库 run_search(惰性 import A库 模块)
  match_substances    物质名(en+同义词+中文) → 各本地库最优命中
  *_region_means      各库的 脑区→数值 取值
  build_report        总统计(物质汇总/每物质Top脑区/矩阵/热点脑区/覆盖率)
  export_excel        多 sheet Excel 导出(path 或 BytesIO)

被 lit_view.py(网页) 与 lit_cli.py(命令行) 共用, 不依赖 streamlit。
"""
from __future__ import annotations

import importlib
import io
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

import query_engine as qe
import render as rd
import i18n

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "db"
PROC = ROOT / "data" / "processed"

SRC_MV3D, SRC_AGING, SRC_MBSMA, SRC_MS = (
    "MetaVision3D", "Aging atlas", "MBSMA", "METASPACE")
# 有定量脑区值的来源, 顺序即"主源"优先级
VALUE_SOURCES = [SRC_MV3D, SRC_AGING, SRC_MBSMA]

# A库 中文趋势 → 英文(论文/英文界面用)
TREND_EN = [
    ("升高为主", "Predominantly up"),
    ("降低为主", "Predominantly down"),
    ("方向不一致", "Inconsistent direction"),
    ("偏升高", "Mostly up"),
    ("偏降低", "Mostly down"),
    ("有差异", "Altered"),
    ("摘要未见明确方向", "no clear direction in abstracts"),
]


def trend_en(t: str) -> str:
    """A库 中文趋势串 → 英文; 括号方向计数 (↑n/↓m) 原样保留。"""
    s = str(t or "")
    if not s:
        return ""
    out = s
    for zh, en in TREND_EN:
        out = out.replace(zh, en)
    return out

DEFAULT_A_LIB = ROOT.parent / "A-lib" / "pubmed_meta_miner"


def a_lib_dir() -> "Path":
    """A-lib tool directory. Candidate order: A_LIB_DIR env var, then
    development layouts (../A-lib, ../A库), then self-contained layouts
    (ROOT/A-lib for GitHub clones, ROOT/A库 for the portable edition)."""
    env = os.environ.get("A_LIB_DIR")
    cands = ([Path(env)] if env else []) + [
        ROOT.parent / "A-lib" / "pubmed_meta_miner",
        ROOT.parent / "A库" / "pubmed_meta_miner",
        ROOT / "A-lib" / "pubmed_meta_miner",
        ROOT / "A库" / "pubmed_meta_miner",
    ]
    for c in cands:
        if (c / "pubmed_meta_miner.py").exists():
            return c
    return cands[-1]

# A库 中文类别 → 英文显示名 (程序界面零中文)
CATEGORY_EN = {
    "氨基酸类": "Amino acids",
    "神经递质与神经活性物质类": "Neurotransmitters & neuroactive substances",
    "脂质类": "Lipids",
    "胆汁酸类": "Bile acids",
    "短链脂肪酸类": "Short-chain fatty acids",
    "能量代谢与小分子代谢物类": "Energy & small-molecule metabolites",
    "维生素类": "Vitamins",
    "微量元素与金属类": "Trace elements & metals",
    "激素类": "Hormones",
    "细胞因子与炎症标志物类": "Cytokines & inflammatory markers",
    "自定义": "Custom",
}
_EN2ZH_CATEGORY = {v: k for k, v in CATEGORY_EN.items()}


def en_categories() -> list[str]:
    """英文类别名列表(顺序同 A库 SUBSTANCE_CATEGORIES)。"""
    try:
        zh = list(a_module().SUBSTANCE_CATEGORIES.keys())
    except Exception:
        zh = list(CATEGORY_EN.keys())[:-1]
    return [CATEGORY_EN.get(k, k) for k in zh]


def zh_category(en_name: str) -> str:
    """英文类别名 → A库 中文键; 已是中文键则原样返回。"""
    return _EN2ZH_CATEGORY.get(en_name, en_name)


def category_label_en(zh_name: str) -> str:
    return CATEGORY_EN.get(str(zh_name), str(zh_name))


def translate_log(msg: str) -> str:
    """把 A库 run_search 的中文日志行翻译成英文(模板化替换)。"""
    s = str(msg)
    if not re.search(r"[\u4e00-\u9fff]", s):
        return s
    s = re.sub(r"（[^（）]*）", "", s)            # 中文括号注(如中文物质名)
    s = s.replace("【", "[").replace("】", "]").replace("……", "...")
    for zh, en in TREND_EN:                       # 趋势尾巴 → 英文
        if zh in s:
            s = s.replace(zh, en)
    reps = [
        ("正在查询 MeSH 主题词", "Querying MeSH terms for precision"),
        ("疾病检索块：", "Disease block: "),
        ("组织检索块：", "Tissue block: "),
        ("疾病：", "Disease: "),
        ("组织/部位：", "Tissue: "),
        ("对照研究", "control studies"),
        ("，提示差异", ", differential"),
        ("提示差异", "differential"),
        ("篇", ""),
        ("检索失败", "search failed"),
        ("完成", "done"),
        ("：", ": "),
    ]
    for a, b in reps:
        s = s.replace(a, b)
    # 用户输入的中文疾病/组织原样回显 → 只保留翻译后的英文部分
    s = re.sub(r"Disease: (.+?)\s*→\s*(.+)", r"Disease: \2", s)
    s = re.sub(r"Tissue: (.+?)\s*→\s*(.+)", r"Tissue: \2", s)
    return s


_pmm = None


# ---------------------------------------------------------------- A库 接入
def a_module():
    """惰性导入 A库 主模块(tkinter 懒加载, 此处仅用到纯函数与 run_search)。"""
    global _pmm
    if _pmm is None:
        path = a_lib_dir()
        if not (path / "pubmed_meta_miner.py").exists():
            raise FileNotFoundError(
                f"找不到 A库 程序: {path}\\pubmed_meta_miner.py "
                f"(可用环境变量 A_LIB_DIR 指定)")
        sys.path.insert(0, str(path))
        _pmm = importlib.import_module("pubmed_meta_miner")
    return _pmm


@lru_cache(maxsize=1)
def substance_lexicon() -> dict:
    """A库 物质词典: en_lower → (en, cn, (synonyms...))。"""
    pmm = a_module()
    out = {}
    for cat in pmm.SUBSTANCE_CATEGORIES.values():
        for s in cat:
            out[s["en"].lower()] = (s["en"], s["cn"], tuple(s["syn"]))
    return out


def aliases_of(en: str, cn: str = "") -> list[str]:
    """物质查询别名集 = en + A库同义词 + 中文别名。"""
    lex = substance_lexicon()
    rec = lex.get(str(en).lower())
    out = [str(en)]
    if rec:
        out += list(rec[2])
        cn = cn or rec[1]
    if cn:
        out.append(cn)
    seen, uniq = set(), []
    for a in out:
        if a and a.lower() not in seen:
            seen.add(a.lower())
            uniq.append(a)
    return uniq


def parse_result_excel(path) -> dict:
    """解析 A库 输出的结果 Excel(汇总 + 检索设置)。"""
    xl = pd.ExcelFile(path)
    df = pd.read_excel(xl, "汇总")
    df.columns = [str(c).strip() for c in df.columns]
    ren = {"物质(英文)": "en", "物质(中文)": "cn", "对照研究文献总数": "total",
           "提示差异文献数": "diff", "差异占比": "ratio",
           "趋势(文献投票)": "trend", "差异文献示例PMID": "pmids", "状态": "status"}
    df = df.rename(columns=ren)
    df["en"] = df["en"].astype(str).str.strip()
    df["cn"] = df["cn"].fillna("").astype(str).str.strip()
    df["trend"] = df["trend"].fillna("").astype(str)
    df["pmids"] = df["pmids"].fillna("").astype(str)
    df["diff"] = pd.to_numeric(df["diff"], errors="coerce").fillna(0).astype(int)
    df["total"] = pd.to_numeric(df["total"], errors="coerce").fillna(0).astype(int)
    meta = {}
    if "检索设置" in xl.sheet_names:
        s = pd.read_excel(xl, "检索设置", header=0)
        kv = dict(zip(s.iloc[:, 0].astype(str), s.iloc[:, 1]))
        meta = {
            "disease": str(kv.get("疾病（检索用英文）")
                           or kv.get("疾病（输入）", "")),
            "disease_input": str(kv.get("疾病（输入）", "")),
            "tissue": str(kv.get("组织/部位（检索用英文）")
                          or kv.get("组织/部位（输入）", "")),
            "category": category_label_en(str(kv.get("物质种类", ""))),
            "run_time": str(kv.get("运行时间", "")),
        }
    return {"substances": df, "meta": meta, "path": str(path)}


def run_pubmed(disease, tissue, category, custom_text="", *,
               humans_only=True, exclude_reviews=True, filter_negation=True,
               year_from="", year_to="", api_key="", email="",
               log=print, progress=None, cancel_event=None) -> dict:
    """Online A-lib search; accepts English category display names.

    Returns the same structure as parse_result_excel. The A-lib module's
    Chinese log lines are translated to English before reaching `log`."""
    pmm = a_module()
    zh_cat = zh_category(category)          # EN display name → zh key
    substances, cat_label = pmm.resolve_substances(zh_cat, custom_text)
    cfg = pmm.RunConfig(
        disease=disease, tissue=tissue, substances=substances,
        category_label=cat_label, humans_only=humans_only,
        exclude_reviews=exclude_reviews, filter_negation=filter_negation,
        year_from=str(year_from), year_to=str(year_to), api_key=api_key)
    if email:
        cfg.email = email
    wrapped_log = (lambda m, _log=log: _log(translate_log(m))) if log else None
    results, meta = pmm.run_search(cfg, log=wrapped_log, progress=progress,
                                   cancel_event=cancel_event)
    meta = dict(meta)
    meta["category"] = category_label_en(meta.get("category", ""))
    rows = [{"en": r.en, "cn": r.cn,
             "total": r.total if r.status == "OK" else 0,
             "diff": r.diff if r.status == "OK" else 0,
             "ratio": r.ratio, "trend": r.trend,
             "pmids": ", ".join(r.example_pmids), "status": r.status}
            for r in results]
    return {"substances": pd.DataFrame(rows), "meta": meta, "path": ""}


# ---------------------------------------------------------------- 本地库池
def _aliases_of_name(name) -> list[str]:
    """拆出一个库内名字的别名: ';' 组合与括号缩写(如 gamma-Aminobutyric Acid (GABA))。"""
    s = str(name).strip().rstrip(";")
    out = [s]
    out += [t.strip().rstrip(";") for t in s.split(";") if t.strip()]
    out += [t.strip() for t in re.findall(r"\(([^)]+)\)", s) if t.strip()]
    seen, uniq = set(), []
    for a in out:
        if a and a.lower() not in seen:
            seen.add(a.lower())
            uniq.append(a)
    return uniq


@lru_cache(maxsize=1)
def _pools() -> dict:
    """各库候选池: source → DataFrame(norm, display)。norm 归一键, display 显示名。"""
    pools: dict[str, pd.DataFrame] = {}

    stats = qe.load_stats()
    mv_names = sorted(stats.compound.dropna().unique()) if not stats.empty else []
    pools[SRC_MV3D] = pd.DataFrame({
        "norm": [qe._norm(n) for n in mv_names], "display": mv_names,
        "alias": mv_names})

    aging = pd.read_parquet(DB / "aging_brain.parquet") \
        if (DB / "aging_brain.parquet").exists() else pd.DataFrame()
    rows = []
    if not aging.empty:
        for nm in aging.metabolite.unique():
            for a in _aliases_of_name(nm):
                rows.append((qe._norm(a), nm, a))
    pools[SRC_AGING] = pd.DataFrame(rows, columns=["norm", "display", "alias"]) \
        .drop_duplicates("norm")

    mb = qe.load_mbsma()
    rows = []
    if not mb.empty:
        for nm in mb.metabolites.dropna().unique():
            for a in _aliases_of_name(nm):
                rows.append((qe._norm(a), nm, a))
    pools[SRC_MBSMA] = pd.DataFrame(rows, columns=["norm", "display", "alias"]) \
        .drop_duplicates("norm")

    ann_p = DB / "metaspace_annotations.parquet"
    if ann_p.exists():
        ann = pd.read_parquet(ann_p)
        names = ann["name"].dropna().unique()
        rows = []
        for nm in names:
            for a in _aliases_of_name(nm):
                rows.append((qe._norm(a), nm, a))
        pools[SRC_MS] = pd.DataFrame(rows, columns=["norm", "display", "alias"]) \
            .drop_duplicates("norm")
    else:
        pools[SRC_MS] = pd.DataFrame(columns=["norm", "display", "alias"])
    return pools


def _score_against(aliases: list[str], pool: pd.DataFrame) -> tuple[int, str]:
    """别名集 vs 候选池: 0=归一精确, 1=前缀, 2=括号缩写, 99=未命中。

    不做自由文本包含: 'acetic acid' 不应命中 '3,4-Dihydroxyphenylacetic acid'
    或 '4-heptanoyl butyric acid' 这类衍生物; 缩写走括号形式 '(GABA)'。"""
    if pool.empty:
        return 99, ""
    best = (99, "")
    for a in aliases:
        qn = qe._norm(a)
        if not qn:
            continue
        s = pool["norm"]
        m = s == qn
        if m.any():
            return 0, str(pool.loc[m.idxmax(), "display"])
        if best[0] > 1 and len(qn) >= 3:
            m = s.str.startswith(qn)
            if m.any():
                best = (1, str(pool.loc[m.idxmax(), "display"]))
        if best[0] > 2 and len(qn) >= 2:
            pat = rf"\({re.escape(a.strip())}\)"
            m = pool["alias"].astype(str).str.contains(
                pat, regex=True, flags=re.IGNORECASE)
            if m.any():
                best = (2, str(pool.loc[m.idxmax(), "display"]))
    return best


def match_substances(substances: pd.DataFrame) -> pd.DataFrame:
    """批量匹配: 每物质 → 各库 (命中名, 分数)。"""
    pools = _pools()
    out = []
    for _, r in substances.iterrows():
        aliases = aliases_of(r["en"], r.get("cn", ""))
        row = {"en": r["en"], "cn": r.get("cn", "")}
        for src, pool in pools.items():
            score, disp = _score_against(aliases, pool)
            row[f"{src}_hit"] = disp if score <= 2 else ""
            row[f"{src}_score"] = score
        out.append(row)
    return pd.DataFrame(out)


# ---------------------------------------------------------------- 脑区取值
@lru_cache(maxsize=1024)
def _coronal_cached(sample, omic, raw):
    return rd.coronal_stats(sample, omic, raw)


def mv3d_region_means(compound: str) -> pd.DataFrame:
    """MV3D: 每 sample×omic 的脑区均值(体素加权) + 合并行。空表=无该物质。"""
    stats = qe.load_stats()
    if stats.empty:
        return pd.DataFrame()
    sub = stats[stats.compound == compound]
    frames = []
    for (sample, omic, raw), g in sub.groupby(["sample", "omic", "compound_raw"]):
        cs = _coronal_cached(sample, omic, raw)
        if cs.empty:
            continue
        m = cs.groupby("region_key").apply(
            lambda x: np.average(x["mean"], weights=x["n_voxels"]),
            include_groups=False).rename("mean")
        n = cs.groupby("region_key")["n_voxels"].sum().rename("n_voxels")
        d = pd.concat([m, n], axis=1).reset_index()
        d.insert(0, "omic", omic)
        d.insert(0, "sample", sample)
        frames.append(d)
    if not frames:
        return pd.DataFrame()
    per = pd.concat(frames, ignore_index=True)
    pooled = (per.groupby("region_key")
                  .apply(lambda x: np.average(x["mean"], weights=x["n_voxels"]),
                         include_groups=False)
                  .rename("mean").reset_index())
    pooled.insert(0, "omic", "")
    pooled.insert(0, "sample", "(all samples pooled)")
    pooled["n_voxels"] = (per.groupby("region_key")["n_voxels"].sum()
                          .reindex(pooled.region_key).to_numpy())
    return pd.concat([pooled, per], ignore_index=True)


@lru_cache(maxsize=1)
def _aging_df() -> pd.DataFrame:
    p = DB / "aging_brain.parquet"
    return pd.read_parquet(p) if p.exists() else pd.DataFrame()


def aging_region_means(metabolite: str) -> pd.DataFrame:
    """衰老图谱: 脑区 → 浓度 ng/g (年龄×性别合并, n 加权)。"""
    df = _aging_df()
    if df.empty:
        return pd.DataFrame()
    sub = df[df.metabolite == metabolite]
    if sub.empty:
        return pd.DataFrame()
    g = sub.groupby(["major", "region_full"], as_index=False)
    out = g.apply(lambda x: pd.Series({
        "conc": np.average(x["conc_mean"], weights=x["n"]),
        "n": x["n"].sum()}), include_groups=False)
    out = out.reset_index()
    return out[["major", "region_full", "conc", "n"]]


def mbsma_region_means(metabolites: str) -> pd.DataFrame:
    """MBSMA: 脑区 × 生理状态 丰度, mean=三状态平均。"""
    mb = qe.load_mbsma()
    if mb.empty:
        return pd.DataFrame()
    sub = mb[mb.metabolites == metabolites]
    if sub.empty:
        return pd.DataFrame()
    piv = sub.pivot_table(index="region_code", columns="condition_label",
                          values="mean", aggfunc="mean")
    out = piv.mean(axis=1).rename("mean").reset_index()
    for c in piv.columns:  # 保留各状态明细列
        out[str(c)] = piv[c].to_numpy()
    return out


@lru_cache(maxsize=1)
def _ms_ann_min() -> pd.DataFrame:
    p = DB / "metaspace_annotations.parquet"
    if not p.exists():
        return pd.DataFrame(columns=["name", "dataset_id"])
    return pd.read_parquet(p, columns=["name", "dataset_id"])


def metaspace_presence(display_names: list[str]) -> tuple[int, int]:
    """METASPACE 离线只能报命中规模: (注释条数, 数据集数)。"""
    if not display_names:
        return 0, 0
    ann = _ms_ann_min()
    hit = ann[ann["name"].isin(display_names)]
    return len(hit), int(hit.dataset_id.nunique())


# ---------------------------------------------------------------- 汇总报表
def _region_label(code: str, lang: str = "zh") -> str:
    zh = i18n.name(i18n.REGION, code, lang, code)
    return code if zh == code else f"{code}·{zh}"


def _primary_source(match_row: pd.Series) -> tuple[str, str]:
    for src in VALUE_SOURCES:
        if match_row.get(f"{src}_hit"):
            return src, match_row[f"{src}_hit"]
    return "", ""


def build_report(substances: pd.DataFrame, *, top_n: int = 5,
                 progress=None) -> dict:
    """输入 A库 物质表(en/cn/total/diff/trend/...), 输出总统计五表。"""
    matches = match_substances(substances)
    top_rows, matrix_rows, sum_rows = [], [], []
    region_values: dict[str, dict] = {}   # en → {region_code: 原始值}
    region_unit: dict[str, str] = {}
    used_regions: dict[str, dict] = {}

    n = len(substances)
    for i, (_, r) in enumerate(substances.iterrows(), 1):
        if progress:
            progress(i, n, str(r["en"]))
        m = matches.iloc[i - 1]
        src, hit_name = _primary_source(m)

        values: pd.Series | None = None      # index=region_code, value=数值
        unit = ""
        if src == SRC_MV3D:
            d = mv3d_region_means(hit_name)
            d = d[d["sample"] == "(all samples pooled)"]
            if not d.empty:
                values = d.set_index("region_key")["mean"]
                unit = "MALDI intensity (relative)"
        elif src == SRC_AGING:
            d = aging_region_means(hit_name)
            if not d.empty:
                values = d.set_index("major")["conc"]
                unit = "ng/g fresh weight"
        elif src == SRC_MBSMA:
            d = mbsma_region_means(hit_name)
            if not d.empty:
                values = d.set_index("region_code")["mean"]
                unit = "MBSMA abundance (relative)"

        norm = None
        if values is not None and len(values):
            order = values.sort_values(ascending=False)
            region_values[str(r["en"])] = {str(k): float(v)
                                           for k, v in order.items()}
            region_unit[str(r["en"])] = unit
            vmax = order.iloc[0]
            norm = (order / vmax if vmax and vmax > 0 else order * 0)
            for code, v in order.head(top_n).items():
                top_rows.append({
                    "Substance": r["en"],
                    "Source": src, "Matched": hit_name,
                    "Rank": len([t for t in top_rows
                                 if t["Substance"] == r["en"]]) + 1,
                    "Region": code, "Region name": _region_label(code, "en"),
                    "Value": float(v), "Normalized": float(norm[code]),
                    "Unit": unit})
            mr = {"Substance": r["en"], "Source": src}
            for code in norm.index:
                mr[_region_label(code, "en")] = round(float(norm[code]), 3)
            matrix_rows.append(mr)
            for code in order.head(3).index:
                d_ = used_regions.setdefault(code, {"top3_count": 0,
                                                    "norm_sum": 0.0})
                d_["top3_count"] += 1
                d_["norm_sum"] += float(norm[code])

        ms_names = [x for x in (m[f"{s}_hit"] for s in
                   (SRC_MV3D, SRC_AGING, SRC_MBSMA, SRC_MS)) if x]
        ms_ann, ms_ds = metaspace_presence(ms_names)
        top_txt = "; ".join(
            f"{t['Region name']} {t['Value']:,.4g}"
            for t in top_rows if t["Substance"] == r["en"])
        sum_rows.append({
            "Substance": r["en"],
            "Control studies": r.get("total", 0),
            "Differential studies": r.get("diff", 0),
            "Trend": trend_en(r.get("trend", "")),
            "Primary source": src or "Not found",
            "Matched name": hit_name,
            "MV3D hit": m[f"{SRC_MV3D}_hit"],
            "Aging hit": m[f"{SRC_AGING}_hit"],
            "MBSMA hit": m[f"{SRC_MBSMA}_hit"],
            "METASPACE (ann/ds)": f"{ms_ann}/{ms_ds}" if ms_ann else "-",
            "Top regions": top_txt or "-",
            "Example PMIDs": r.get("pmids", "")})

    # 覆盖率
    cov_rows = []
    for src in (SRC_MV3D, SRC_AGING, SRC_MBSMA, SRC_MS):
        hits = int((matches[f"{src}_hit"].astype(bool)).sum())
        cov_rows.append({"Source": src, "Matched": hits,
                         "Input": n, "Coverage": hits / n if n else 0.0})
    any_hit = matches[[f"{s}_hit" for s in
                      (SRC_MV3D, SRC_AGING, SRC_MBSMA, SRC_MS)]].any(axis=1)
    unmatched = matches.loc[~any_hit, "en"].tolist()

    hotspot = pd.DataFrame([
        {"Region": c, "Region name": _region_label(c, "en"),
         "Top-3 count": d["top3_count"],
         "Mean norm.": round(d["norm_sum"] / d["top3_count"], 3)}
        for c, d in used_regions.items()]).sort_values(
        ["Top-3 count", "Mean norm."], ascending=False) \
        if used_regions else pd.DataFrame()

    return {
        "Summary": pd.DataFrame(sum_rows),
        "Top regions": pd.DataFrame(top_rows),
        "Matrix": pd.DataFrame(matrix_rows),
        "Hotspots": hotspot.reset_index(drop=True),
        "Coverage": pd.DataFrame(cov_rows),
        "_unmatched": unmatched,
        "_matches": matches,
        "_region_values": region_values,
        "_region_unit": region_unit,
    }


def export_excel(out, report: dict, label: str = ""):
    """多 sheet Excel; out 可为路径/BytesIO。返回写入字节(便于网页下载)。"""
    sheets = {k: v for k, v in report.items()
              if not k.startswith("_") and isinstance(v, pd.DataFrame)}
    note = pd.DataFrame({"Notes": [
        f"Label: {label or 'MSPAN literature-to-atlas report'}",
        "Primary-source priority: MetaVision3D > Aging atlas > MBSMA; "
        "METASPACE presence is reported as annotation/dataset counts only.",
        "Matrix and hotspot values are per-substance normalized "
        "(highest region = 1); compare rankings, not absolute concentrations.",
        "Literature statistics derive from PubMed text-mining direction "
        "voting; verify PMIDs manually before publication.",
    ]})
    rd.export_excel(out, {**sheets, "Notes": note})
    if isinstance(out, (io.BytesIO,)):
        return out.getvalue()
    with open(out, "rb") as f:
        return f.read()
