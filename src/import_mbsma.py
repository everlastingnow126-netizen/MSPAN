# -*- coding: utf-8 -*-
"""
从 MBSMA 前端 JS 数据块(data/ref/mbsma/chunk-*.js)解析出
"代谢物 x 脑区 x 麻醉状态" 丰度表,存为 Parquet + CSV。

数据块发现:浏览页路由 chunk-KWYJYVTM.js 中有一张
  case"{状态}{脑区}":return yield import("./chunk-XXXX.js")
映射表,状态前缀 C=清醒 I=吸入麻醉 A=腹腔麻醉。
每个数据块是一个 JS 对象数组 var e=[{mz:...,Region:"CB",...},...]。
"""
import json
import re
import sys
from pathlib import Path

import pandas as pd

MBSMA_DIR = Path(__file__).resolve().parents[1] / "data" / "ref" / "mbsma"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "processed" / "db"

CONDITION_LABELS = {
    "C": "Waking (清醒对照)",
    "I": "Inhalation anesthesia / isoflurane (吸入麻醉)",
    "A": "Intraperitoneal anesthesia / avertin (腹腔麻醉)",
}

REGION_NAMES = {
    "CTX": "Cerebral cortex (大脑皮层)",
    "CC": "Corpus callosum (胼胝体)",
    "HP": "Hippocampus (海马)",
    "TH": "Thalamus (丘脑)",
    "HY": "Hypothalamus (下丘脑)",
    "CNU": "Cerebral nuclei (大脑核团/尾状核)",
    "OLF": "Olfactory bulb (嗅球)",
    "P": "Pons (脑桥)",
    "CB": "Cerebellum (小脑)",
    "MB": "Midbrain (中脑)",
    "MY": "Medulla (延髓)",
}


def parse_chunk_map(route_chunk: Path) -> dict:
    """从路由 chunk 提取 {状态+脑区: chunk文件名} 映射。"""
    text = route_chunk.read_text(encoding="utf-8", errors="replace")
    pairs = re.findall(
        r'case"([CIA][A-Z]{1,4})":\s*return\s+yield\s+import\("\./(chunk-[A-Z0-9]+\.js)"\)',
        text,
    )
    return dict(pairs)


def split_js_records(array_body: str):
    """把 JS 数组体按顶层 {..} 拆开(字符串内的花括号/引号不参与计数)。"""
    records, depth, start, in_str, esc = [], 0, None, False, False
    for i, ch in enumerate(array_body):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                records.append(array_body[start : i + 1])
                start = None
    return records


FIELD_RE = re.compile(r'(\w+):"((?:[^"\\]|\\.)*)"')


def parse_records(chunk_path: Path) -> list:
    text = chunk_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"var \w+\s*=\s*\[", text)
    if not m:
        return []
    body = text[m.end() - 1 :]
    end = body.rfind("]")
    body = body[: end + 1]
    out = []
    for rec in split_js_records(body):
        fields = dict(FIELD_RE.findall(rec))
        if fields:
            out.append(fields)
    return out


def main():
    route_chunk = MBSMA_DIR / "chunk-KWYJYVTM.js"
    chunk_map = parse_chunk_map(route_chunk)
    print(f"路由映射: {len(chunk_map)} 个 数据块 (期望 11脑区 x 3状态 = 33)")

    rows = []
    for key, fname in sorted(chunk_map.items()):
        cond, region = key[0], key[1:]
        path = MBSMA_DIR / fname
        if not path.exists():
            print(f"!! 缺少数据块文件 {fname}, 先运行下载")
            continue
        recs = parse_records(path)
        print(f"{key:6s} {fname:22s} 记录数 {len(recs)}")
        for r in recs:
            rows.append(
                {
                    "condition": cond,
                    "condition_label": CONDITION_LABELS.get(cond, cond),
                    "region_code": r.get("Region", region),
                    "region_name": REGION_NAMES.get(r.get("Region", region), region),
                    "metabolites": r.get("Metabolites", ""),
                    "mz": r.get("mz", ""),
                    "formula": r.get("Formula", ""),
                    "adduct": r.get("Adduct", ""),
                    "ion_mode": r.get("Ion", ""),
                    "kegg": r.get("KEGG", ""),
                    "hmdb": r.get("Compound_ID", ""),
                    "super_class": r.get("Super_Class", ""),
                    "class": r.get("Class", ""),
                    "sub_class": r.get("Sub_Class", ""),
                    "mean": float(r["mean"]) if r.get("mean") else float("nan"),
                    "median": float(r["median"]) if r.get("median") else float("nan"),
                }
            )

    df = pd.DataFrame(rows)
    if df.empty:
        print("未解析到任何记录, 退出")
        sys.exit(1)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT_DIR / "mbsma_regions.parquet", index=False)
    print(f"\n总计 {len(df)} 行, {df['metabolites'].nunique()} 个独立物质名条目")
    print("按 状态x脑区 分组计数:")
    print(df.groupby(["condition", "region_code"]).size().unstack(fill_value=0))

    # 校验: 与网页默认表(CB, C 状态)抽查一致
    ccb = df[(df.condition == "C") & (df.region_code == "CB")]
    ciliatine = ccb[ccb.metabolites.str.contains("Ciliatine", na=False)]
    if not ciliatine.empty:
        row = ciliatine.iloc[0]
        ok = abs(row["mean"] - 4.611105e-03) < 1e-9
        print(f"\n校验 Ciliatine/CB/C: mean={row['mean']:.6e} (期望 4.611105e-03) -> {'通过' if ok else '失败'}")
    df.to_csv(OUT_DIR / "mbsma_regions.csv", index=False, encoding="utf-8-sig")
    print(f"\n已写出: {OUT_DIR/'mbsma_regions.parquet'} 和 mbsma_regions.csv")


if __name__ == "__main__":
    main()
