# -*- coding: utf-8 -*-
"""
从 METASPACE (metaspace2020.eu) 批量拉取小鼠脑 MSI 数据集的
注释(物质名/mz/分子式/数据库)与离子图像 URL,建立本地可查索引。

GraphQL 端点匿名可用;数据按 数据集→注释→isotopeImages[0].url 组织。
离子图 PNG 不全量下载,查询展示时按需下载并缓存。

用法:
  python src/import_metaspace.py            # 全量(可能上千数据集,较久)
  python src/import_metaspace.py 60         # 只拉前 60 个数据集
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "processed" / "db"
API = "https://metaspace2020.eu/graphql"

MOUSE = "Mus musculus (mouse)"
BRAIN_PARTS = ["Brain", "brain", "Whole brain", "whole brain", "mouse brain",
               "Brain tissue", "brain tissue"]


def gq(query, variables=None, retries=4):
    body = {"query": query}
    if variables:
        body["variables"] = variables
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"})
    last = None
    for t in range(retries):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=90))
            if r.get("errors"):
                raise RuntimeError(f"GraphQL: {r['errors'][0]['message'][:120]}")
            return r["data"]
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError,
                RuntimeError) as e:  # noqa: PERF203
            last = e
            time.sleep(3 + 2 * t)
    raise RuntimeError(f"GraphQL 请求失败: {last}")


def fetch_datasets(limit=None):
    """按 organismPart 逐项枚举小鼠脑数据集,去重合并。"""
    seen, rows = {}, []
    for part in BRAIN_PARTS:
        off = 0
        while True:
            q = ('{ allDatasets(filter:{organism:"%s", organismPart:"%s"}, '
                 'offset:%d, limit:100) '
                 '{ id name organismPart polarity group{ shortName } '
                 'analyzer { type } maldiMatrix submitter{ name } } }'
                 % (MOUSE, part, off))
            d = gq(q)
            ds = d["allDatasets"]
            for x in ds:
                if x["id"] in seen:
                    continue
                seen[x["id"]] = True
                rows.append({
                    "dataset_id": x["id"], "dataset_name": x["name"],
                    "organism_part": x.get("organismPart"),
                    "polarity": x.get("polarity"),
                    "group": (x.get("group") or {}).get("shortName"),
                    "submitter": (x.get("submitter") or {}).get("name"),
                    "analyzer": (x.get("analyzer") or {}).get("type"),
                    "matrix": x.get("maldiMatrix"),
                })
            if len(ds) < 100:
                break
            off += 100
            if limit and len(rows) >= limit:
                break
        if limit and len(rows) >= limit:
            break
    return pd.DataFrame(rows)


def fetch_annotations(dataset_name: str, max_pages=40):
    """按数据集真实名称(非 id)拉取全部注释。"""
    ann, off = [], 0
    while True:
        q = ('{ allAnnotations(filter:{datasetName:"%s", fdrLevel:0.1}, '
             'offset:%d, limit:1000) '
             '{ mz sumFormula ionFormula chemMod adduct database '
             'fdrLevel possibleCompounds { name } '
             'isotopeImages { url } dataset { id name } } }'
             % (dataset_name, off))
        d = gq(q)
        got = d["allAnnotations"]
        for a in got:
            imgs = a.get("isotopeImages") or []
            names = ";".join(sorted({p["name"] for p in
                                     (a.get("possibleCompounds") or [])}))
            ann.append({
                "dataset_id": (a.get("dataset") or {}).get("id", ""),
                "mz": a["mz"],
                "sum_formula": a.get("sumFormula"),
                "ion_formula": a.get("ionFormula"),
                "chem_mod": a.get("chemMod"),
                "adduct": a.get("adduct"),
                "name": names or a.get("sumFormula"),
                "database": a.get("database"),
                "fdr": a.get("fdrLevel"),
                "image_url": imgs[0]["url"] if imgs else None,
            })
        if len(got) < 1000:
            break
        off += 1000
        if off >= max_pages * 1000:
            break
    return ann


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    ds_path = OUT_DIR / "metaspace_datasets.parquet"
    ann_path = OUT_DIR / "metaspace_annotations.parquet"
    done_path = OUT_DIR / "metaspace_done.json"

    if ds_path.exists():
        ds = pd.read_parquet(ds_path)
        print(f"已有数据集索引 {len(ds)} 个")
    else:
        print("枚举小鼠脑数据集…")
        ds = fetch_datasets(limit)
        ds.to_parquet(ds_path, index=False)
        print(f"共 {len(ds)} 个脑数据集 -> {ds_path.name}")

    done = json.loads(done_path.read_text()) if done_path.exists() else []
    ann_all = (pd.read_parquet(ann_path).to_dict("records")
               if ann_path.exists() else [])
    n_start = len(ann_all)
    name_by_id = dict(zip(ds.dataset_id, ds.dataset_name))
    todo = [d for d in ds.dataset_id.tolist() if d not in done]
    if limit:
        todo = todo[:limit]
    print(f"待抓取注释的数据集: {len(todo)} (已有 {len(done)})")

    t0 = time.time()
    for i, did in enumerate(todo, 1):
        try:
            ann_all.extend(fetch_annotations(name_by_id[did]))
        except Exception as e:  # noqa: BLE001
            print(f"  [{i}/{len(todo)}] {did} 失败: {str(e)[:80]}")
            continue
        done.append(did)
        if i % 10 == 0 or i == len(todo):
            pd.DataFrame(ann_all).to_parquet(ann_path, index=False)
            done_path.write_text(json.dumps(done))
            el = time.time() - t0
            print(f"  [{i}/{len(todo)}] 累计注释 {len(ann_all):,} "
                  f"({el/60:.1f} 分钟, {i/el*60:.1f} 个/分)")

    if ann_all:
        df = pd.DataFrame(ann_all)
        df.to_parquet(ann_path, index=False)
        print(f"\n完成: {len(ds)} 数据集, {len(df):,} 条注释 "
              f"(本次新增 {len(df)-n_start:,})")
        print(f"物质名(去重): {df['name'].nunique():,}")
        print(f"数据库分布: {df.database.value_counts().head(8).to_dict()}")
    print("输出:", ann_path)


if __name__ == "__main__":
    main()
