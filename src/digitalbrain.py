# -*- coding: utf-8 -*-
"""
Digital Brain · Mouse Single-Cell Spatial Transcriptomics Atlas 客户端。
https://mouse.digital-brain.cn/spatial-omics  (snRNA-seq + Stereo-seq,
29,655 基因 / 308 细胞簇 / 600 万细胞, 示例样本 mouse_f001 左半球矢状冠状切片)

开放接口(匿名可用):
  GET /cell/api/v1/regions/                     脑区树(1377 区, Allen 色)
  GET /cell/api/v1/samples/                     样本与切片
  GET /cell/api/v1/samples/cells/types          细胞簇(类/亚类/计数)
  GET /cell/api/v1/distribution/cells           全细胞 脑区分布
  GET /gene//names?part=penk                    基因名自动补全(按切片)
  GET /gene//api/v1/distribution/gene
        ?sampleId=mouse_f001&geneName=Penk      基因 → {脑区id: 表达量}

本模块额外把 1377 个细分区聚合到本系统的 14 个主要脑区(major),
供「图谱总览」分区填色图直接使用。
"""
import json
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

BASE = "https://mouse.digital-brain.cn/spatial-omics"
REF = Path(__file__).resolve().parents[1] / "data" / "ref"
DEFAULT_SAMPLE = "mouse_f001"

# 顶层脑区 acronym → 本系统 major
TOP2MAJOR = {
    "CTX": "CTX", "OLF": "OLF", "HP": "HP", "CNU": "CNU", "STR": "CNU",
    "PAL": "CNU", "TH": "TH", "HY": "HY", "MB": "MB", "P": "P", "MY": "MY",
    "CB": "CB", "CC": "CC", "FT": "FT", "VS": "VS", "CTXsp": "CTXsp",
    "ROOT": None, "GREY": None,
}


def _get(url: str, retries=3):
    last = None
    for t in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0",
                              "Accept": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=90))
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"请求失败 {url}: {last}")


@st.cache_data(ttl=86400, show_spinner=False)
def region_table() -> pd.DataFrame:
    """脑区表(本地缓存优先): id, acronym, name, parentId。"""
    f = REF / "digitalbrain_regions.json"
    if not f.exists():
        data = _get(f"{BASE}/cell/api/v1/regions/")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    rd_ = json.loads(f.read_text(encoding="utf-8"))["regionData"]
    rows = [{"id": int(v["id"]), "acronym": v.get("acronym", ""),
             "name": v.get("name", ""), "parentId": int(v.get("parentId", 1)),
             "color": v.get("colorAllen", "")} for v in rd_.values()]
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def region_major_map() -> dict:
    """digital-brain regionId → 本系统 major:
    沿 parentId 向上走祖先链,遇到第一个 acronym 能映射到 major 的祖先即归属
    (Allen 命名层级化:皮层区的祖先链上必有 CTX,丘脑区必有 TH …)。"""
    df = region_table()
    parent = dict(zip(df.id, df.parentId))
    acro = dict(zip(df.id, df.acronym))
    # 特殊键优先(避免 CTXsp 被 CTX 前缀抢先)
    keys = list(TOP2MAJOR.keys())

    def match(ac: str) -> str | None:
        if not ac:
            return None
        if ac in TOP2MAJOR:
            return TOP2MAJOR[ac]
        au = ac.upper()
        for k in keys:
            if k and k != "ROOT" and k != "GREY" and au.startswith(k.upper()):
                return TOP2MAJOR[k]
        return None

    out = {}
    for rid in df.id:
        major = None
        seen = set()
        cur = rid
        while True:
            a = acro.get(cur, "")
            m = match(a)
            if m is not None:
                major = m
                break
            p = parent.get(cur)
            if p is None or p == cur or cur in seen:
                break
            seen.add(cur)
            cur = p
        out[rid] = major
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def gene_names(part: str) -> list:
    """基因名自动补全(返回去重列表, 大小写不敏感)。"""
    if not part:
        return []
    r = _get(f"{BASE}/gene//names?part={urllib.parse.quote(part)}")
    names = set()
    for lst in (r.get("result") or {}).values():
        names.update(lst)
    return sorted(names)


@st.cache_data(ttl=86400, show_spinner=False)
def gene_distribution_raw(sample_id: str, gene: str) -> dict:
    """{regionId: 表达量} 原始字典。"""
    r = _get(f"{BASE}/gene//api/v1/distribution/gene"
             f"?sampleId={sample_id}&geneName={urllib.parse.quote(gene)}")
    return {int(k): float(v) for k, v in r.items()}


@st.cache_data(ttl=86400, show_spinner=False)
def cell_types(sample_id: str = DEFAULT_SAMPLE) -> pd.DataFrame:
    r = _get(f"{BASE}/cell/api/v1/samples/cells/types?sampleId={sample_id}")
    return pd.DataFrame(r)


def values_by_major(sample_id: str, gene: str) -> dict:
    """基因表达聚合到主要脑区: {major: 表达量加和}。"""
    dist = gene_distribution_raw(sample_id, gene)
    mmap = region_major_map()
    out = {}
    for rid, v in dist.items():
        m = mmap.get(int(rid))
        if m:
            out[m] = out.get(m, 0.0) + float(v)
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def all_cells_distribution(sample_id: str = DEFAULT_SAMPLE) -> dict:
    r = _get(f"{BASE}/cell/api/v1/distribution/cells?sampleId={sample_id}")
    return {int(k): float(v) for k, v in r.items()}


# urllib.parse 在模块级只引用一次
import urllib.parse  # noqa: E402
